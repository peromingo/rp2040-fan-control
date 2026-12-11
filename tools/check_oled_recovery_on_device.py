"""Maintenance-only check of the OLED candidate already running in RAM.

Host must verify STOPPED and exclusive serial ownership first. Stops normal
control during REPL; orders both existing PWM objects to maximum, uses only the
OLED adapter, and leaves the application interrupted for reviewed recovery.
No device files are written. A synthetic bus exception is not an electrical test.
"""
def _oled_run_check(ns):
    errors = []
    for name in ('fan1', 'fan2'):
        try:
            ns[name].duty_u16(65535)
        except Exception as error:
            errors.append(name)
            print('PWM ERROR', name, repr(error))
    if errors:
        raise RuntimeError('No se pudieron asegurar ambos PWM')

    screen = ns['oled']
    clock = ns['time']
    if getattr(screen, 'VERSION', None) != '0.1.0-oled-recovery-rc1':
        raise RuntimeError('No esta activo el candidato OLED esperado')
    if ns.get('display_on') is not True:
        raise RuntimeError('Esta prueba requiere display_on=True')
    if screen.stage != 'ready' or not screen.available:
        print('Estado inicial:', screen.status())
        raise RuntimeError('La OLED no esta lista antes de la prueba')

    pwm_before = (ns['fan1'].duty_u16(), ns['fan2'].duty_u16())
    sata_before = (ns['g14'].value(), ns['g24'].value())
    packet_before = ns['last_valid_packet']
    print('Estado inicial:', screen.status())

    def until(done, limit_ms, wanted=True):
        start = clock.ticks_ms()
        while clock.ticks_diff(clock.ticks_ms(), start) < limit_ms:
            screen.service(clock.ticks_ms(), wanted)
            if done():
                return clock.ticks_diff(clock.ticks_ms(), start)
            clock.sleep_ms(10)
        print('Estado al agotar plazo:', screen.status())
        raise RuntimeError('Plazo agotado en prueba OLED')

    initializations = screen.initializations
    frames = screen.frames_sent
    if not screen.request_recovery(clock.ticks_ms()):
        raise RuntimeError('La peticion manual no fue aceptada')
    manual_ms = until(lambda: screen.available and screen.stage == 'ready'
                      and screen.initializations > initializations
                      and screen.frames_sent > frames, 5000)
    print('Recuperacion manual completada, ms:', manual_ms)

    class FaultBus:
        def writeto(self, address, data):
            if address != 0x3c:
                raise RuntimeError('Direccion I2C inesperada')
            raise OSError('OLED_TEST_INJECTED')

    failures = screen.failures
    initializations = screen.initializations
    frames = screen.frames_sent
    screen.bus = FaultBus()
    screen.show()
    until(lambda: screen.failures > failures, 1000)
    if screen.stage != 'backoff' or screen.available or 'OLED_TEST_INJECTED' not in screen.last_error:
        raise RuntimeError('No se registro el fallo simulado esperado')
    fault_since = screen.since
    print('Fallo simulado registrado; esperando reintento automatico de 30 s')
    auto_ms = until(lambda: screen.available and screen.stage == 'ready'
                    and screen.initializations > initializations
                    and screen.frames_sent > frames, 40000)
    if clock.ticks_diff(clock.ticks_ms(), fault_since) < screen.RETRY_MS:
        raise RuntimeError('Reintento anterior al plazo previsto')
    print('Recuperacion automatica completada, ms:', auto_ms)

    initializations = screen.initializations
    ns['display_on'] = False
    if not screen.request_recovery(clock.ticks_ms()):
        raise RuntimeError('No se acepto la comprobacion con pantalla apagada')
    until(lambda: screen.available and screen.stage == 'ready'
          and screen.initializations > initializations
          and screen.powered is False, 5000, False)
    print('Recuperacion manual respeta el apagado: SI')
    frames = screen.frames_sent
    ns['display_on'] = True
    until(lambda: screen.available and screen.powered is True
          and screen.frames_sent > frames, 5000)

    pwm_after = (ns['fan1'].duty_u16(), ns['fan2'].duty_u16())
    sata_after = (ns['g14'].value(), ns['g24'].value())
    if pwm_after != pwm_before or sata_after != sata_before:
        raise RuntimeError('Cambio inesperado en PWM o niveles SATA')
    if ns['last_valid_packet'] != packet_before:
        raise RuntimeError('La prueba altero el instante de trama termica')
    result = {'manual_ok': True, 'automatic_ok': True, 'screen_off_preserved': True,
              'manual_ms': manual_ms, 'automatic_ms': auto_ms,
              'pwm_unchanged_after_setup': True, 'sata_levels_unchanged': True,
              'thermal_timestamp_unchanged': True, 'final_oled': screen.status()}
    print('RESULTADO OLED:', result)
    print('Programa interrumpido y PWM al 100 %. Mantener array detenido.')
    return result

if globals().get("OLED_RECOVERY_MAINTENANCE") is True:
    OLED_RECOVERY_TEST_RESULT = _oled_run_check(globals())
elif __name__ == "__main__":
    raise RuntimeError("Maintenance flag missing; do not run on an active array")
