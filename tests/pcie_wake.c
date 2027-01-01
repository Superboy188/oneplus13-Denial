// SPDX-License-Identifier: GPL-2.0-only
/* Actual PCI OF wake function; IRQ/GPIO providers are fault-injection stubs. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define IRQ_TYPE_LEVEL_LOW 8
#define IRQ_TYPE_LEVEL_HIGH 4
#define pci_err(...) ((void)0)
struct device { int unused; };
struct pci_dev { struct device dev; };
struct gpio_desc { bool active_low; };
static int gpio_irq, request_error, type_error, requested, irq_type, cleared, enabled;
static int gpiod_to_irq(struct gpio_desc *g) { return gpio_irq; }
static bool gpiod_is_active_low(struct gpio_desc *g) { return g->active_low; }
static int dev_pm_set_dedicated_wake_irq(struct device *d, int irq) { requested++; return request_error; }
static int irq_set_irq_type(int irq, int type) { irq_type=type; return type_error; }
static void dev_pm_clear_wake_irq(struct device *d) { cleared++; }
static void device_init_wakeup(struct device *d, bool value) { enabled=value; }
/* ACTUAL FUNCTION */
int main(void) {
 struct pci_dev dev; struct gpio_desc gpio; int cases=0;
 for (int test=0;test<5;test++) {
  gpio_irq=225; request_error=type_error=requested=irq_type=cleared=enabled=0;
  gpio.active_low=test!=1;
  if (test==2) gpio_irq=-6;
  if (test==3) request_error=-5;
  if (test==4) type_error=-22;
  pci_configure_wake_irq(&dev,&gpio);
  assert(requested==(test!=2));
  assert(irq_type==(test==2||test==3?0:test==1?IRQ_TYPE_LEVEL_HIGH:IRQ_TYPE_LEVEL_LOW));
  assert(cleared==(test==4)); assert(enabled==(test<2)); cases++;
 }
 printf("PCI OF WAKE#: %d actual C polarity/error cases passed\n",cases);
}
