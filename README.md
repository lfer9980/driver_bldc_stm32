# Driver BLDC con STM32

La NUCLEO-F334R8 y tres gate drivers IR2101 sustituyen al driver comercial de un motor **Anaheim BLWR231D-36V-4000** (BLDC con sensores Hall). La potencia sale de una fuente **S-400-12** (12 V). Es la versión mínima: conmutación de 6 pasos, velocidad en lazo abierto con potenciómetro, arranque/paro, dirección, freno y protecciones básicas.

## Estructura

```
driver-bldc-stm32/
├── README.md
├── docs/
│   ├── SPEC.md               requisitos, identificación de fases (F0), pruebas, BOM y lista de compras
│   ├── CUBEMX.md             configuración del .ioc e integración en main.c
│   ├── RIESGOS.md            qué puede salir mal y cómo se evita
│   ├── bldc_6_pasos.html     explicador interactivo (tutorial + glosario). Ábrelo en el navegador
│   └── MOTORES_PASOS_VS_BLDC.md   pasos vs. BLDC, aplicaciones industriales y papel del encoder
├── hardware/
│   ├── Esquematico Driver BLDC STM32.pdf   4 hojas carta: esquemático (1–2) y armado en protoboard (3–4)
│   └── gen_schematic.py                    fuente del PDF (python3 + rsvg-convert)
├── driver-bldc-stm32.ioc     configuración de CubeMX (regenera Core/, Drivers/, cmake/)
├── Core/                     código de CubeMX + el driver:
│   ├── Inc/bldc.h            API: bldc_init(), bldc_loop()
│   ├── Inc/bldc_config.h     parámetros y tabla HALL_TO_STEP (lo único que se edita)
│   └── Src/bldc.c            driver completo
└── test/
    ├── host_sim.c            banco virtual: corre bldc.c en la PC contra un motor simulado
    └── stubs/main.h          HAL falso para el banco virtual
```

## Orden de trabajo

| # | Paso | Documento |
|---|---|---|
| 1 | Comprar material | SPEC §10 |
| 2 | **F0:** identificar fases y Hall con multímetro y LEDs, sin la STM32 | SPEC §5 |
| 3 | Armar en protoboard (hojas 3–4 del PDF). Antes de F4, pasar la potencia a placa perforada | `hardware/` |
| 4 | Crear el proyecto en CubeIDE e integrar el firmware | CUBEMX.md |
| 5 | **F1:** probar el puente sin motor | SPEC §6.1 |
| 6 | **F2:** prueba de alineación → pegar la tabla en `bldc_config.h` | SPEC §6.2 |
| 7 | **F3:** primer giro a 30 % máx. | SPEC §6.3 |
| 8 | **F4:** subir a 95 % y probar todas las funciones | SPEC §6.4 |

## Uso

| Control | Acción |
|---|---|
| B1 (botón azul) | Arranca / para |
| Potenciómetro | Velocidad (duty 0 – `DUTY_MAX_PM`) |
| SW1 (DIR) | Sentido. Solo se acepta con el motor parado |
| SW2 (FRENO) | Mantener = freno dinámico. Presionado al encender = prueba de alineación |
| LD2 | Apagado IDLE · fijo RUN · 1 Hz BRAKE · 4 Hz FAULT |
| UART (115200) | Solo depuración: tabla de alineación y causa de falla |

## Cómo se verificó

- El firmware compila sin advertencias (`-Wall -Wextra`) contra un HAL falso.
- En el banco virtual (`test/host_sim.c`):
  - La prueba de alineación genera la tabla correcta.
  - El motor arranca y la velocidad sigue al potenciómetro.
  - El freno detiene el rotor y la dirección invierte el giro.
  - Las fallas de bloqueo, Hall roto, sobrecorriente y tabla vacía actúan como dice la SPEC.
  - Con IR2101, un vigilante revisa cada cambio del puente: 0 eventos con HIN y LIN encendidos a la vez y 0 encendidos sin tiempo muerto. Si se quita el tiempo muerto del código, el vigilante marca cientos.
- **Falta lo importante: el banco real.** Los números del motor (velocidad, corriente) se confirman en F0–F4.

## Extras posibles

Lazo cerrado, límite de corriente por hardware, encoder, pantalla, telemetría, 36 V y FOC: ver SPEC §8, cada uno con su BOM.
