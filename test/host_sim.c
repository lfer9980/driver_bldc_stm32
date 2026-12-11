/* Banco virtual en la PC. Compilar desde la raíz del repo:
 *   gcc -std=gnu11 -Itest/stubs -ICore/Inc test/host_sim.c Core/Src/bldc.c -lm -o sim && ./sim 0
 * Modo 0 = prueba de alineación; 6 = alineación con HALL_B suelto; 1 = tabla vacía. Para los modos 2–5 (marcha, bloqueo, Hall roto)
 * primero llena HALL_TO_STEP con la tabla que imprime el modo 0. */
/* Banco virtual: motor BLDC simplificado + HAL falso alrededor de bldc.c */
#include "main.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "bldc.h"
#include "bldc_config.h"
GPIO_TypeDef gA, gB, gC;
static TIM_TypeDef tim1_regs; TIM_HandleTypeDef htim1 = { &tim1_regs }; ADC_HandleTypeDef hadc1; UART_HandleTypeDef huart2;
static uint32_t tick; static double theta = 10.0, omega = 0; /* grados eléctricos, grados/ms */
static int sd[3]; static int b1=0, brk=0, dirsw=0, hall_broken=0, locked=0; static double pot=0;
static uint16_t *adcbuf; static double ibus=0; static int quiet=0;
static int stuck_hi=0; /* máscara de Hall pegados en 1 (cable suelto: el pull-up lo sube) */
static uint8_t hall_code(void){ if(hall_broken) return 0;
  double t=fmod(theta+30.0+3600.0,360.0); int s=(int)(t/60.0)%6;
  static const uint8_t C[6]={5,4,6,2,3,1}; return C[s]|stuck_hi; }
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *p, uint16_t pin){
  uint8_t h=hall_code();
  if(p==GPIOB&&pin==GPIO_PIN_3) return (h>>2)&1; if(p==GPIOB&&pin==GPIO_PIN_5) return (h>>1)&1; if(p==GPIOB&&pin==GPIO_PIN_4) return h&1;
  if(p==GPIOC&&pin==GPIO_PIN_13) return b1?0:1; if(p==GPIOA&&pin==GPIO_PIN_7) return brk?0:1; if(p==GPIOA&&pin==GPIO_PIN_6) return dirsw?0:1; return 1; }
/* --- Vigilante de shoot-through (modo IR2101): HIN y LIN nunca juntos, y con espera entre ambos --- */
static int pend_hi_off[3], pend_lo_off[3]; int shoot_errors = 0, deadtime_errors = 0;
void stub_nop(void){ for(int i=0;i<3;i++){ pend_hi_off[i]=0; pend_lo_off[i]=0; } }
static void set_sd(int i, int v){
#if GATE_DRIVER_IR2101
  if(v && !sd[i]){ if(htim1.Instance->CCR[i]>0) shoot_errors++; if(pend_hi_off[i]) deadtime_errors++; }
  if(!v && sd[i]) pend_lo_off[i]=1;
#endif
  sd[i]=v; }
void stub_set_ccr(TIM_HandleTypeDef *h, uint32_t ch, uint32_t v){ int i=(int)(ch/4u);
#if GATE_DRIVER_IR2101
  if(v>0 && h->Instance->CCR[i]==0){ if(sd[i]) shoot_errors++; if(pend_lo_off[i]) deadtime_errors++; }
  if(v==0 && h->Instance->CCR[i]>0) pend_hi_off[i]=1;
#endif
  h->Instance->CCR[i]=v; }
void HAL_GPIO_WritePin(GPIO_TypeDef *p, uint16_t pin, GPIO_PinState s){
  if(p==GPIOB&&pin==GPIO_PIN_10) set_sd(0,s); if(p==GPIOC&&pin==GPIO_PIN_7) set_sd(1,s); if(p==GPIOB&&pin==GPIO_PIN_6) set_sd(2,s); }
uint32_t HAL_GetTick(void){ return tick; }
static void physics_ms(void){
  /* vector del estator: + = SD1 y CCR>0 ; - = SD1 y CCR=0 ; flotando = SD0 */
  double ax=0, ay=0; int nplus=0, nminus=0; double duty=0;
  for(int i=0;i<3;i++){ double a=i*120.0*M_PI/180; uint32_t ccr=htim1.Instance->CCR[i];
#if GATE_DRIVER_IR2101
    if(!sd[i] && ccr==0) continue;   /* flotando */
#else
    if(!sd[i]) continue;
#endif
    if(ccr>0){ ax+=cos(a); ay+=sin(a); nplus++; duty=ccr/3600.0; } else { ax-=cos(a); ay-=sin(a); nminus++; } }
  double torque=0; double wmax=1500.0*2*360/60000.0; /* grados eléctricos/ms a 1500 rpm, 2 pares */
  if(nplus && nminus){ double ang=atan2(ay,ax); double d=ang-theta*M_PI/180;
    double drive = (duty - (nplus==1&&nminus==1 ? omega/wmax : 0)); /* back-EMF solo en marcha */
    torque = 4.0*drive*sin(d); ibus = fabs(drive)*2.8*duty; }
  else if(nminus==3){ torque = -4.0*omega/wmax; ibus=0; }  /* freno dinámico */
  else ibus=0;
  if(locked){ omega=0; } else { omega += (torque - 0.6*omega/wmax*0.05)*0.02; omega *= 0.985; theta += omega; }
  if(adcbuf){ adcbuf[0]=(uint16_t)(pot*4095); adcbuf[1]=(uint16_t)(ibus*0.1/3.3*4095); }
}
extern void HAL_GPIO_EXTI_Callback(uint16_t);
static uint8_t last_h;
static void step_ms(void){ tick++; physics_ms(); uint8_t h=hall_code(); if(h!=last_h){ uint8_t ch=h^last_h; last_h=h;
  if(ch&4) HAL_GPIO_EXTI_Callback(GPIO_PIN_3); else if(ch&2) HAL_GPIO_EXTI_Callback(GPIO_PIN_5); else HAL_GPIO_EXTI_Callback(GPIO_PIN_4);} }
void HAL_Delay(uint32_t ms){ for(uint32_t i=0;i<ms;i++) step_ms(); }
HAL_StatusTypeDef HAL_TIM_PWM_Start(TIM_HandleTypeDef *h, uint32_t ch){(void)h;(void)ch;return HAL_OK;}
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(ADC_HandleTypeDef *h, uint32_t m){(void)h;(void)m;return HAL_OK;}
HAL_StatusTypeDef HAL_ADC_Start_DMA(ADC_HandleTypeDef *h, uint32_t *buf, uint32_t n){(void)h;(void)n;adcbuf=(uint16_t*)buf;return HAL_OK;}
HAL_StatusTypeDef HAL_UART_Transmit(UART_HandleTypeDef *h, const uint8_t *d, uint16_t n, uint32_t t){(void)h;(void)t; if(!quiet) fwrite(d,1,n,stdout); return HAL_OK;}
static void run(uint32_t ms){ for(uint32_t i=0;i<ms;i++){ step_ms(); bldc_loop(); } }
static double rpm(void){ return omega*60000.0/360.0/2.0; }
static void press_b1(void){ b1=1; run(60); b1=0; run(60); }
static const char *SN[]={"IDLE","RUN","BRAKE","FAULT"};
static void report(void){ printf("[sim] shoot-through: %d  | encendidos sin tiempo muerto: %d\n", shoot_errors, deadtime_errors); }
int main(int argc,char**argv){ atexit(report);
  int mode = argc>1 ? argv[1][0]-'0' : 0;
  htim1.Instance->ARR=3599; last_h=hall_code();
  if(mode==6){ stuck_hi=2; mode=0; } /* 6 = alineación con HALL_B suelto */
  if(mode==0){ brk=1; bldc_init(); brk=0; run(100); printf("\n[sim] estado %s\n", SN[bldc_get_state()]); return 0; }
  quiet=1; bldc_init(); quiet=0; run(50);
  if(mode==1){ press_b1(); printf("[sim] tabla vacia -> %s falla %d\n", SN[bldc_get_state()], bldc_get_fault()); return 0; }
  /* modos 2+: tabla ya llena (compilado con -DFILLED) */
  pot=1.0; press_b1();
  for(int t=0;t<6;t++){ run(500); printf("[sim] t=%4u ms  estado %-5s  rpm %7.1f  ibus %.2f A\n", tick, SN[bldc_get_state()], rpm(), ibus); }
  if(mode==2){ pot=0.4; run(2000); printf("[sim] pot 40%% -> rpm %.1f\n", rpm());
    brk=1; run(400); printf("[sim] freno 400 ms -> %s rpm %.1f\n", SN[bldc_get_state()], rpm()); brk=0; run(100);
    printf("[sim] suelto freno -> %s\n", SN[bldc_get_state()]);
    dirsw=1; run(100); press_b1(); run(2000); printf("[sim] DIR=reversa -> rpm %.1f (%s)\n", rpm(), SN[bldc_get_state()]); }
  if(mode==5){ pot=0.4; run(1500); locked=1; run(1200); printf("[sim] bloqueo a pot 40%% -> %s falla %d\n", SN[bldc_get_state()], bldc_get_fault()); }
  if(mode==3){ locked=1; run(1200); printf("[sim] rotor bloqueado -> %s falla %d\n", SN[bldc_get_state()], bldc_get_fault()); }
  if(mode==4){ hall_broken=1; run(5); printf("[sim] hall 000 -> %s falla %d\n", SN[bldc_get_state()], bldc_get_fault()); hall_broken=0; press_b1(); printf("[sim] B1 -> %s\n", SN[bldc_get_state()]); }
  return 0; }
