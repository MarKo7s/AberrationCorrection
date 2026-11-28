from pylab import *
from scipy.optimize import minimize, Bounds
import time
from threading import Thread

from ..backends import pmDhSNR
from ._common import OptimStop, _format_log_value, _logger


class ModMuxAberrationCorrectionMMF:
    def __init__(self, slmEgine, zernikeEngine, digitalHolographyEngine, modeMuxLauncherEngine, slmWidget = None, zernikeWidget = None, optiMethod = 'SNR', MMF_type = 'GI'):
        """ Class to optimize SLM zernikes to inject modes into the MMF using the MMF itself and digital holography as SNR powemeter
        Ideally, optimization could be extended to other kind of fibres and other optimization metrics as IL or MDL (although this will requiere a batch process).
        Although it oculd be easily implemented, just wrapping the routine in the pm.get_metric()"""
        self.slm = slmEgine
        self.z = zernikeEngine
        self.modMuxLauncher = modeMuxLauncherEngine
        self.dh = digitalHolographyEngine

        #! This are for visualization poirposes
        self.slmWidget = slmWidget
        self.zernikeWidget = zernikeWidget

        self._optiData = None
        self._reset_opti_data()
        self._optiCenterData = None
        self._reset_opti_center_data()
        self._stop_optimization = False
        self._thread = None
        self.znk_last_result = {}
        self.center_last_result = {}

        self.slm_delay = 0.200
        self.opti_max_val_search = 5
        self.center_max_val_search = 100

        self._optiMethod = optiMethod 
        self._supported_optiMethods = ['SNR'] #Maybe one day 'IL', 'MDL' as well
        self._MMF_type = MMF_type
        self._supported_MMF_types = ['GI']

        self._OptitargetModeGroup = 8
        self._OptiPatternMask: np.ndarray = None

        self._opti_passes = 1
        self._opti_ftol = 0.01
        self._opti_xtol_cnt = 1
        self._opti_xtol_znk = 0.01

        if optiMethod not in self._supported_optiMethods:
            raise ValueError(f"optiMethod {optiMethod!r} not in {self._supported_optiMethods}")
        if MMF_type not in self._supported_MMF_types:
            raise ValueError(f"MMF_type {MMF_type!r} not in {self._supported_MMF_types}")

        # DigHolo wrapped as a pm: measure() -> SNR [dB]
        if optiMethod == 'SNR':
            self.pm = pmDhSNR(
                digitalHolographyEngine,
                mode_group=self._OptitargetModeGroup,
                fibre_type=MMF_type,
            )
        else:
            raise ValueError(f"No pm backend for optiMethod {optiMethod!r}")

    def set_opti_target_mode_group(self, mode_group):
        self._OptitargetModeGroup = mode_group
        set_mg = getattr(self.pm, "set_mode_group", None)
        if callable(set_mg):
            set_mg(mode_group)

    def set_opti_passes(self, passes):
        if passes < 1:
            raise ValueError(f"passes {passes!r} must be at least 1")
        self._opti_passes = passes

    def _prepare_SLM_for_optimization(self):
        #Load pattern so later is just On / Off
        self._generate_pattern_mask()

        self.slm.ModMuxMask.H.pattern = self._OptiPatternMask
        self.slm.ModMuxMask.V.pattern = self._OptiPatternMask
        self.slm.resetAttenuation() #reset potentiall attenuation
        #Also make sure zernikes are enabled
        self.slm.ModMuxMask.H.zernikes_enabled = True
        self.slm.ModMuxMask.V.zernikes_enabled = True
        #The routine then just switch on off one side of the slm



    def _generate_pattern_mask(self):
        #We generate the mask using the modelauncher engine.
        _maskGroup = self._OptitargetModeGroup
        _launcher = self.modMuxLauncher
        n = _launcher.num_modes

        start = 0
        stop = n
        if self._MMF_type == 'GI':
            start = _maskGroup * (_maskGroup - 1) // 2
            end = start + _maskGroup
            if end > n:
                raise ValueError(f"MG {_maskGroup} needs modes [{start}:{end}), library has {n}")
            
            w = np.zeros(n, dtype=np.complex128)
            w[start:end] = np.exp(1j * 2 * np.pi * np.random.rand(_maskGroup)) / np.sqrt(_maskGroup)
            self.modMuxLauncher.synthesize_patterns(w, w, emit=False)
            # same mask both pols → keep one reference for prepare
            self._OptiPatternMask = self.modMuxLauncher.pattern_H
  

    def _reset_opti_data(self):
        self._optiData = {
        'pw_current': None,
        'pw_best': None,
        'pw_init': None,
        'pow_ref': None,
        'iteration': 0,
        'best_iteration': None,
        'best_coefs': None,
        'coeff_diff': None,
        'coefs_init': None,
        'converged': False,
        'Apw': None,
        
        }       #!This is a dictionary that will be used to store the optimization data.

    def _reset_opti_center_data(self):
        self._seen_SNR = {}
        self._optiCenterData = {
            'best_snr': None,
            'snr_init': None,
            'SNR_diff': None,
            'iteration': 0,
            'best_iteration': None,
            'converged': False,
            'center_best': None,
            'center_diff': None,
            'center_init': None,
        }



    def pre_optimization_routine(self):
        # Here we can make sure some setting are in place:
        # Everything to be run in the main thread before the optimization routine starts
        self.slmWidget._panel_h.pattern_cb.setChecked(False)
        self.slmWidget._panel_v.pattern_cb.setChecked(False)
        self.slmWidget.disable_user_interface()
        
        self.zernikeWidget.setEnabled(False)



    def post_optimization_routine(self):
        ## Run async is a work around to lunch post_optimization_routine in the different thread (no main)
        self.slmWidget.enable_user_interface(run_async = True)
        self.zernikeWidget.enable_user_interface(True, run_async = True)

    def _log_run_summary(self, data, title):
        """Write one finished step. Warning when the user stopped it."""
        if data["converged"]:
            header = f"{title} converged"
        else:
            header = f"{title} stopped before convergence"
        lines = [header]
        for key, value in data.items():
            lines.append(f"  {key}: {_format_log_value(value)}")
        message = "\n".join(lines)
        if data["converged"]:
            _logger.info(message)
        else:
            _logger.warning(message)

    def _log_routine_plan(self, pol, keys):
        """One line describing the polarizations and steps about to run."""
        pols = " then ".join(pol)
        znk_keys = [k for k in keys if k != "center"]
        do_center = "center" in keys
        n_pass = getattr(self, "_opti_passes", 1)
        if do_center and znk_keys:
            steps = f"{n_pass} pass(es) of zernike ({', '.join(znk_keys)}) then center"
        elif do_center:
            steps = f"{n_pass} pass(es) of center"
        elif znk_keys:
            steps = f"{n_pass} pass(es) of zernike ({', '.join(znk_keys)})"
        else:
            steps = "no center and no zernike groups"
        _logger.info("Routine started. Polarizations: %s. For each: %s.", pols, steps)


    def optimize(self, pol, aberrations):
        """ Start the aberration correction optimization on input aberrations on polarization pol,
        if tilt bias not provided it will optimized around the current tilt +- max value. The idea is that
        if provided we always stay around a set tilt. This is done so we can mantain desired 1st difraction order. """

        if pol not in ['H', 'V', 'HV']:
            print(f"Invalid polarization: {pol}")
            return

        self._stop_optimization = False
        self.znk_last_result = {}
        self.center_last_result = {}
        self.pre_optimization_routine()

        self._thread = Thread(target = self._optimize_thread, args= (pol, *aberrations), daemon = True )
        self._thread.start()

    def _optimize_thread(self, pol, *key):
        self._log_routine_plan(pol, key)
        znk_keys = tuple(k for k in key if k != "center")
        do_center = "center" in key

        for pass_idx in range(self._opti_passes):
            if self._stop_optimization:
                break
            _logger.info("Optimizer: Pass %s/%s", pass_idx + 1, self._opti_passes)

            abort_passes = False
            for target_pol in pol:
                if self._stop_optimization:
                    abort_passes = True
                    break

                if target_pol == 'H':
                    tilt_bias = [self.z.tilt_x_h, self.z.tilt_y_h]
                else:
                    tilt_bias = [self.z.tilt_x_v, self.z.tilt_y_v]

                if znk_keys:
                    self._reset_opti_data()
                    znk_success = self._opti_znks_thread(
                        target_pol, *znk_keys,
                        max_val=self.opti_max_val_search,
                        tilt_bias=tilt_bias,
                    )
                    if self._stop_optimization or not znk_success:
                        abort_passes = True
                        break

                if do_center:
                    self._reset_opti_center_data()
                    center_success = self._opti_center_thread(
                        target_pol, when=f"pass {pass_idx + 1}"
                    )
                    if self._stop_optimization or not center_success:
                        abort_passes = True
                        break

            if abort_passes:
                break

        self.post_optimization_routine() #Restore widgets to free-run mode



    def _opti_znks_thread(self, pol, *keys, max_val = 5, tilt_bias = [0, 0]):
        x0, idxs = self.z.filter_coefficients_by_aberration_keys(pol, *keys)
        if len(idxs) == 0:
            return False

        aberrations = ", ".join(str(key) for key in keys)
        _logger.info("Zernike optimization started: %s %s", pol, aberrations)

        if 'tilt' in keys:
            tilt_bias = tilt_bias
            idxs = array(idxs)
            tilt_x_idx = where( idxs == 1)
            tilt_y_idx = where( idxs == 2)
            x0[tilt_x_idx] -= tilt_bias[0]
            x0[tilt_y_idx] -= tilt_bias[1]
        else:
            tilt_bias = None

        x_commit = False
        success = False

        #! Initialize optimization data
        self._optiData['coefs_init'] = x0.copy()
        snr = self._apply_znk_and_measure(x0, pol, idxs, tilt_bias, delay = self.slm_delay, restore_coefs=True) #Sample power with initial coefs
        # Zero all power as first value
        self._optiData['pw_init'] = 0
        self._optiData['pow_ref'] = snr
        self._optiData['best_coefs'] = x0.copy()
        self._optiData['pw_best'] = 0

        try:
            #! Powell method
            res = minimize(
                self._loss_function_zernike, x0,
                args=(pol, idxs, tilt_bias, self.slm_delay, True),
                method="Powell",
                bounds=Bounds(-max_val, max_val),
                options=dict(
                    disp=True,
                    ftol=self._opti_ftol,   
                    xtol=self._opti_xtol_znk,   
                    # direc=np.eye(len(x0)),   # optional: start along each Zernike
                ),
            )

            x_commit = True
            success = True

        except OptimStop:
            self._optiData['converged'] = False
            success = False
        
        finally:

            if x_commit:
                self._optiData['converged'] = True
                self._optiData['best_coefs'] = res.x
            else:
                self._optiData['converged'] = False
                   
            self._optiData['coeff_diff'] = self._optiData['best_coefs'] - self._optiData['coefs_init'] 

            p = self._apply_znk_and_measure(self._optiData['best_coefs'], pol, idxs, tilt_bias, delay = self.slm_delay, restore_coefs=False) #Here keep coeffs internally
            self._optiData['pw_best'] = p

            self.z.write_backup_of_zernike_coefs() #update backup of coefs
            self.z.save_coefs(path=self.z.coefs_path) #save coefs to file
            self.zernikeWidget.refresh_all_from_zernikes_async() #Sync the zernikeEngine with widget, triggering the widget will also update modmux widget
            self._store_znk_last_result(pol)
            self._log_run_summary(self._optiData, "Zernike optimization")

        return bool(success) and not self._stop_optimization


    #Loss function to be send to the optimizer

    def _apply_znk_and_measure(self, x, pol, idxs, tilt_bias = None, delay = 0.200, restore_coefs = True):

        w = self.z.w_h if pol == "H" else self.z.w_v #Get coeffcients
        w[idxs] = x

        if tilt_bias is not None:
            w[1] += tilt_bias[0]
            w[2] += tilt_bias[1]

        self.z.calculate_znk_phase_mask(restore_coefs = restore_coefs) #Will generate new mask but coefs are not internally stored

        #! Update znk on mask
        if pol == 'H':
            self.slm.ModMuxMask.H.zernike = self.z.znk_phase_h
        else:
            self.slm.ModMuxMask.V.zernike = self.z.znk_phase_v

        self.slm.setmask(pol = pol)
        time.sleep(delay)
        snr = self.pm.measure()

        return snr

    def _loss_function_zernike(self, x, pol, idxs, tilt_bias = None, delay = 0.200, restore_coefs = True):
        if self._stop_optimization:
            raise OptimStop("Optimization stopped")

        snr = self._apply_znk_and_measure(x, pol, idxs, tilt_bias, delay, restore_coefs)
        self._optiData['pw_current'] = snr

        #! Update best power and coefs if better than current best - This way we keep track
        if  snr > self._optiData['pw_best']:
            self._optiData['Apw'] = snr - self._optiData['pw_best'] 
            self._optiData['pw_best'] = snr
            self._optiData['best_iteration'] = self._optiData['iteration']
            self._optiData['best_coefs'] = x.copy()
            _logger.info(
                "New best at iteration %s: power=%s delta=%s coefs=%s",
                self._optiData['best_iteration'],
                self._optiData['pw_best'],
                self._optiData['Apw'],
                _format_log_value(np.asarray(x)),
            )

        self._optiData['iteration'] += 1

        return -snr

    #!Centering:

    def _get_centering_SNR(self, cc, target_pol):
        #Set new center with offset
        if target_pol == 'H':
            self.slm.setCenters(centerH = cc, centerV = None)
        else:
            self.slm.setCenters(centerH = None, centerV = cc)

        self.slm.setmask(pol=target_pol)

        time.sleep(self.slm_delay)
        SNR_dB = self.pm.measure()
        
        print(f'{target_pol} - center: {cc} - SNR {SNR_dB}')

        return SNR_dB    

    def _centering_loss_function(self, cc, target_pol):

        if self._stop_optimization:
            raise OptimStop("Optimization stopped")

        self._optiCenterData['iteration'] += 1
        
        px = self._closest_px(cc)
        if px in self._seen_SNR:
            return self._seen_SNR[px]

        snr = self._get_centering_SNR(list(px), target_pol)
        loss = -snr
        self._seen_SNR[px] = loss

        if snr > self._optiCenterData['best_snr']:
            self._optiCenterData['best_snr'] = snr
            self._optiCenterData['best_iteration'] = self._optiCenterData['iteration']
            self._optiCenterData['center_best'] = px
            self._optiCenterData['center_diff'] = np.array(px) - self._optiCenterData['center_init']
            self._optiCenterData['SNR_diff'] = snr -  self._optiCenterData['snr_init']
            _logger.info(
                "New best center at iteration %s (%s): SNR=%s delta=%s center=%s",
                self._optiCenterData['best_iteration'],
                target_pol,
                self._optiCenterData['best_snr'],
                self._optiCenterData['SNR_diff'],
                px,
            )

        return loss


    def _opti_center_thread(self, pol, when=""):
        label = f"{pol} {when}".strip()
        _logger.info("Centering started: %s", label)

        center_h, center_v = self.slm.ModMuxMask.get_centers()

        x0 = np.asarray(center_h if pol == "H" else center_v, dtype=float)
        snr = self._get_centering_SNR(x0, pol)
        self._optiCenterData['center_init'] = x0
        self._optiCenterData['best_snr'] = snr
        self._optiCenterData['center_best'] = x0
        self._optiCenterData['snr_init'] = snr

        x_commit = False
        success = False
        try:
            res = minimize(
                self._centering_loss_function, x0,
                args=(pol,),
                method="Powell",
                bounds=Bounds(x0 - self.center_max_val_search, x0 + self.center_max_val_search),
                options=dict(
                    disp=True,
                    ftol=self._opti_ftol,
                    xtol=self._opti_xtol_cnt,
                    direc=np.eye(2),
                ),
            )
            x_commit = True
            success = True
        except OptimStop:
            self._optiCenterData['converged'] = False
            success = False
        
        finally:
            if x_commit:
                self._optiCenterData['converged'] = True
                self._optiCenterData['center_best'] = self._closest_px(res.x)

            #Finish with the best center not matter what
            px = self._optiCenterData['center_best']

            self._get_centering_SNR(px, pol) #This set the final centers
            self.slm.backupCenters()
            self.slm.save()
            self._store_center_last_result(pol)
            self._log_run_summary(self._optiCenterData, f"Centering {label}")

        return bool(success) and not self._stop_optimization

    def _store_znk_last_result(self, pol):
        """Keep this step's coefficients and power, measured against its own first sample."""
        coefs = np.array(self._optiData["best_coefs"], copy=True)
        power = float(self._optiData["pw_best"])
        self.znk_last_result[pol] = {
            "coefs": coefs,
            "power": power,
            "power_improvement": power - 1.0,
            "coef_improvement": np.array(self._optiData["coeff_diff"], copy=True),
        }

    def _store_center_last_result(self, pol):
        """Keep this step's center and SNR, measured against its own first sample."""
        center = np.array(self._optiCenterData["center_best"], dtype=float, copy=True)
        snr = float(self._optiCenterData["best_snr"])
        self.center_last_result[pol] = {
            "center": center,
            "snr": snr,
            "snr_improvement": snr - float(self._optiCenterData["snr_init"]),
            "center_improvement": center - np.asarray(self._optiCenterData["center_init"], dtype=float),
        }

    @staticmethod
    def _closest_px(x):
        return tuple(np.rint(x).astype(int))
