#include <stdint.h>
typedef struct { volatile uint32_t IDR; } GPIO_TypeDef;
extern GPIO_TypeDef gA, gB, gC;
#define GPIOA (&gA)
#define GPIOB (&gB)
#define GPIOC (&gC)
#define GPIO_PIN_3 0x0008u
#define GPIO_PIN_4 0x0010u
#define GPIO_PIN_5 0x0020u
#define GPIO_PIN_6 0x0040u
#define GPIO_PIN_7 0x0080u
#define GPIO_PIN_10 0x0400u
#define GPIO_PIN_13 0x2000u
typedef enum { GPIO_PIN_RESET = 0, GPIO_PIN_SET } GPIO_PinState;
typedef struct { uint32_t ARR; uint32_t CCR[4]; uint32_t CCMR1, CCMR2; } TIM_TypeDef;
typedef struct { TIM_TypeDef *Instance; } TIM_HandleTypeDef;
#define TIM_CCMR1_OC1PE (1u<<3)
#define TIM_CCMR1_OC2PE (1u<<11)
#define TIM_CCMR2_OC3PE (1u<<3)
void stub_nop(void);
#define __NOP() stub_nop()
typedef struct { int x; } ADC_HandleTypeDef;
typedef struct { int x; } UART_HandleTypeDef;
#define TIM_CHANNEL_1 0u
#define TIM_CHANNEL_2 4u
#define TIM_CHANNEL_3 8u
#define ADC_SINGLE_ENDED 0u
void stub_set_ccr(TIM_HandleTypeDef *h, uint32_t ch, uint32_t v);
#define __HAL_TIM_SET_COMPARE(h, ch, v) stub_set_ccr((h), (ch), (v))
#define __HAL_TIM_GET_AUTORELOAD(h) ((h)->Instance->ARR)
typedef enum { HAL_OK = 0, HAL_BUSY } HAL_StatusTypeDef;
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *p, uint16_t pin);
void HAL_GPIO_WritePin(GPIO_TypeDef *p, uint16_t pin, GPIO_PinState s);
uint32_t HAL_GetTick(void);
void HAL_Delay(uint32_t ms);
HAL_StatusTypeDef HAL_TIM_PWM_Start(TIM_HandleTypeDef *h, uint32_t ch);
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(ADC_HandleTypeDef *h, uint32_t m);
HAL_StatusTypeDef HAL_ADC_Start_DMA(ADC_HandleTypeDef *h, uint32_t *buf, uint32_t n);
HAL_StatusTypeDef HAL_UART_Transmit(UART_HandleTypeDef *h, const uint8_t *d, uint16_t n, uint32_t t);
static inline void __disable_irq(void) {}
static inline void __enable_irq(void) {}
