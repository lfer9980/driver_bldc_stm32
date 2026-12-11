/**
 * @file    bldc.h
 * @brief   Driver BLDC de 6 pasos con sensores Hall (NUCLEO-F334R8 + 3× IR2104).
 *
 * Integración en main.c (solo tres líneas, dentro de los bloques USER CODE):
 *
 *   USER CODE BEGIN Includes   ->  #include "bldc.h"
 *   USER CODE BEGIN 2          ->  bldc_init();
 *   USER CODE BEGIN 3          ->  bldc_loop();      (dentro del while(1))
 *
 * bldc.c define HAL_GPIO_EXTI_Callback() y __io_putchar(). Si ya los tienes
 * en otro archivo, quita una de las dos copias.
 */
#ifndef BLDC_H
#define BLDC_H

#include <stdint.h>

/** Estados de la máquina (SPEC §3.1). */
typedef enum {
    BLDC_IDLE = 0,   /**< 3 fases flotando (rueda libre)          */
    BLDC_RUN,        /**< Conmutando                             */
    BLDC_BRAKE,      /**< 3 fases bajas (frenado dinámico)        */
    BLDC_FAULT       /**< 3 fases flotando, LED parpadea a 4 Hz   */
} bldc_state_t;

/** Causa de la última falla. */
typedef enum {
    BLDC_FAULT_NONE = 0,
    BLDC_FAULT_HALL,         /**< Hall leyó 000 o 111 (REQ-MIN-08)        */
    BLDC_FAULT_TABLE,        /**< Código Hall sin entrada en HALL_TO_STEP */
    BLDC_FAULT_STALL,        /**< Motor bloqueado (REQ-MIN-09)            */
    BLDC_FAULT_OVERCURRENT   /**< Corriente de bus > I_TRIP (REQ-MIN-10)  */
} bldc_fault_t;

/**
 * Arranca PWM, ADC y deja el puente apagado.
 * Si FRENO está presionado al llamarla, corre la prueba de alineación
 * (bloqueante, imprime por UART2) y después sigue en IDLE.
 */
void bldc_init(void);

/** Llamar continuamente desde el while(1). Trabaja a 1 ms internamente. */
void bldc_loop(void);

bldc_state_t bldc_get_state(void);
bldc_fault_t bldc_get_fault(void);

#endif /* BLDC_H */
