# Jukebox Controller — Schematic Design
## RP2040 / Raspberry Pi Pico · Rock-Ola 477 replacement

---

## GPIO Pin Map (all 26 available GPIOs used)

| GPIO | Signal    | Direction | Block         |
|------|-----------|-----------|---------------|
| GP0  | SEGA      | OUT       | Segment drive |
| GP1  | SEGB      | OUT       | Segment drive |
| GP2  | SEGC      | OUT       | Segment drive |
| GP3  | SEGD      | OUT       | Segment drive |
| GP4  | SEGE      | OUT       | Segment drive |
| GP5  | SEGF      | OUT       | Segment drive |
| GP6  | SEGG      | OUT       | Segment drive |
| GP7  | GRID1     | OUT       | Grid drive    |
| GP8  | GRID2     | OUT       | Grid drive    |
| GP9  | GRID3     | OUT       | Grid drive    |
| GP10 | GRID4     | OUT       | Grid drive    |
| GP11 | GRID5     | OUT       | Grid drive    |
| GP12 | LED_NOW   | OUT       | Status LEDs   |
| GP13 | LED_YOUR  | OUT       | Status LEDs   |
| GP14 | LED_RESET | OUT       | Status LEDs   |
| GP15 | LED_ADD   | OUT       | Status LEDs   |
| GP16 | COIN      | IN        | Coin input    |
| GP17 | KBD1      | IN        | Keyboard      |
| GP18 | KBD2      | IN        | Keyboard      |
| GP19 | KBD3      | IN        | Keyboard      |
| GP20 | SIDE      | IN        | Mechanism     |
| GP21 | ENCODER   | IN        | Mechanism     |
| GP22 | HOME      | IN        | Mechanism     |
| GP26 | SCAN      | IN        | Mechanism     |
| GP27 | RUN       | OUT       | Mechanism     |
| GP28 | PLAY      | OUT       | Mechanism     |

---

## Block 1 — Power Supply

**Input:** 9.6 V DC from jukebox white connector (red = +V, black = GND).

```
J_PWR (2-pin 5mm screw terminal)
  pin 1 (+9V6) ──── D1 anode
                    D1 (1N4007) cathode ──── C1 (+) ──── U_REG pin 1 (IN)
                                             C1 (–) ──── GND
                                             C2  ──── GND   (100nF, across C1)
  pin 2 (GND) ──── GND

U_REG: LM7805 TO-220
  pin 1 (IN)  : from D1 cathode
  pin 2 (GND) : GND, connect tab to GND plane; use heatsink pad on PCB
  pin 3 (OUT) : +5V rail
               ──── C3 (220µF 10V) (+) to +5V, (–) to GND
               ──── C4 (100nF ceramic) to GND
               ──── LED_PWR anode
               ──── Pico VSYS (pin 39)

LED_PWR: green 3mm LED
  anode  ──── R_PWRLED (1kΩ) ──── +5V
  cathode ──── GND
```

**Components:**
- J_PWR: 2-pin 5mm pitch screw terminal
- D1: 1N4007 (reverse polarity protection)
- C1: 470µF 16V electrolytic
- C2, C4: 100nF 50V ceramic X7R 0805
- U_REG: LM7805 TO-220 (or LD1117S50 SOT-223 if SMD preferred)
- C3: 220µF 10V electrolytic
- LED_PWR: green LED 3mm
- R_PWRLED: 1kΩ 0805

---

## Block 2 — Raspberry Pi Pico Module

Mount on 2×20 2.54mm female pin headers (Pico plugs in from top).

```
Pico pin 39 (VSYS)  ──── +5V
Pico pin 36 (3V3)   ──── 3V3 net (local decoupling only, do not load heavily)
Pico pins 3,8,13,18,23,28,33,38 (GND) ──── GND

C_PICO1: 100nF ceramic between VSYS (pin 39) and GND (closest GND pin)
C_PICO2: 100nF ceramic between 3V3 (pin 36) and GND

Optional: SW_BOOT — momentary tactile between GP0 (pin 1) and GND,
          for bootloader entry if Pico BOOTSEL is inaccessible.
          (only needed during development; omit if Pico accessible)
```

**Pico power note:** VSYS accepts 1.8–5.5 V. Feeding +5V here powers the RP2040
via the onboard switcher. USB can still be connected simultaneously.

---

## Block 3 — Seven-Segment Display Drive

### 3a. Segment sink driver — U2: ULN2803A (DIP-18)

The ULN2803A sinks up to 500 mA per channel, accepts 3.3 V inputs directly
(internal 2.7 kΩ base resistors; Vin = 3.3 V → Ib ≈ 0.7 mA → saturates at up to 150 mA).

```
GP0 (SEGA) ──── U2 pin 1 (IN1) ;  U2 pin 18 (OUT8) ──── R_A  (150Ω) ──── SEG_A bus
GP1 (SEGB) ──── U2 pin 2 (IN2) ;  U2 pin 17 (OUT7) ──── R_B  (150Ω) ──── SEG_B bus
GP2 (SEGC) ──── U2 pin 3 (IN3) ;  U2 pin 16 (OUT6) ──── R_C  (150Ω) ──── SEG_C bus
GP3 (SEGD) ──── U2 pin 4 (IN4) ;  U2 pin 15 (OUT5) ──── R_D  (150Ω) ──── SEG_D bus
GP4 (SEGE) ──── U2 pin 5 (IN5) ;  U2 pin 14 (OUT4) ──── R_E  (150Ω) ──── SEG_E bus
GP5 (SEGF) ──── U2 pin 6 (IN6) ;  U2 pin 13 (OUT3) ──── R_F  (150Ω) ──── SEG_F bus
GP6 (SEGG) ──── U2 pin 7 (IN7) ;  U2 pin 12 (OUT2) ──── R_G  (150Ω) ──── SEG_G bus
            GND ──── U2 pin 8 (IN8, tie low) and pin 9 (GND)
            +5V ──── U2 pin 10 (COM)   ← flyback diode rail
```

R_A–R_G: 150 Ω 0805, rated ≥125 mW (actual ~14 mA × 2.3 V ≈ 32 mW each).

SEG_A–SEG_G are 7 horizontal buses running to ALL five display digit connectors.

### 3b. Grid (common-anode) drivers — Q1–Q5: 2N3906 PNP (TO-92)

One per digit. When GPn = LOW → transistor ON → digit anode = +5V → digit active.
(This matches hal_rp2040.c: grid selected by driving pin LOW.)

For each grid Qn (n = 1..5), GPn = GP7..GP11:

```
+5V ──── Qn Emitter
         Qn Base ──┬──── Rb1 (4.7kΩ) ──── GPn
                   └──── Rb2 (10kΩ)  ──── +5V     ← pull-up ensures clean OFF
         Qn Collector ──── J_DISPn pin (common anode of digit n)
```

When GPn = 0 V: Vbe = (0 − 5) + drop across Rb1 ≈ −1.2 V → transistor ON, Ic ≈ 60 mA ✓
When GPn = 3.3 V: Vb ≈ 3.85 V, Vbe ≈ −1.15 V... still on?

**Correction — use 10 kΩ pull-up to 3V3 not +5V:**
This ensures GPIO HIGH (3.3 V) = transistor OFF.

```
+5V ──── Qn Emitter
         Qn Base ──┬──── Rb1 (4.7kΩ) ──── GPn
                   └──── Rb2 (10kΩ)  ──── 3V3    ← pull-up to 3.3 V
         Qn Collector ──── digit common anode
```

When GPn = 3.3 V: Vb ≈ 3.3 V, Vbe = 3.3 − 5 = −1.7 V → barely ON (marginal)
→ Use a small NPN (BC547) as inverting buffer instead — cleaner logic:

```
GPn ──── Rb1 (10kΩ) ──── NPN (BC547) base
                          NPN emitter ──── GND
                          NPN collector ──┬──── Rb_pnp (10kΩ) ──── +5V
                                          └──── PNP (2N3906) base
+5V ──── PNP emitter
         PNP collector ──── digit common anode
```

When GPn HIGH (3.3 V): NPN on → PNP base pulled low → PNP OFF → digit OFF ✓
When GPn LOW (0 V): NPN off → PNP base pulled to +5V via Rb_pnp → Vbe = 0 → PNP OFF...

**Simplest reliable approach — use logic-level N-channel MOSFET for anode high-side switch:**
Use a P-channel MOSFET (e.g. AO3401, SOT-23) per grid:
- Gate: 3.3 V GPIO
- Source: +5V
- Drain: digit common anode
- Rgs: 100kΩ gate-source (ensures MOSFET OFF when GPIO floating)

When GPn = 0 V: Vgs = 0 − 5 = −5 V → MOSFET ON (Vgs(th) ≈ −1 V for AO3401) ✓
When GPn = 3.3 V: Vgs = 3.3 − 5 = −1.7 V → marginal... still partially on.

**Final solution — dedicated grid driver with 74AHCT1G04 inverters or use active-low NMOS with common-cathode displays.**

### 3c. RECOMMENDED: Switch to common-cathode displays

This eliminates the 3.3 V / 5 V level-shift problem entirely:

- **Common cathode** displays: cathode is the common pin per digit
- **Grid select (cathode sinking):** NPN transistor (BC547) per digit, base driven directly from RP2040 GPIO (3.3 V → ON)
- **Segment anodes:** sourced from +5V through 150 Ω resistors, controlled by... 

Problem: RP2040 GPIOs output 3.3 V, but segment anodes need 5 V source. A high-side P-channel MOSFET or a source driver IC (like TPIC6595) would be needed.

**Truly simplest solution: MAX7219 serial LED driver**

Replace the discrete segment/grid circuit entirely with one IC:
- MAX7219 (SPI, drives up to 8 common-cathode digits at up to 40 mA per segment)
- Only 3 wires from Pico: SPI CLK, MOSI, CS (use GP2/3/4 or any SPI-capable pins)
- Built-in current control (no external current resistors except one RSET per device)
- 2× MAX7219: one for credits display (2 digits), one for selection display (3 digits)

**For this design, we use MAX7219. Update hal_rp2040.c accordingly.**

Revised GP assignments with MAX7219:
- Free up GP0–GP11 (no longer driving segments/grids)
- GP2 = SPI1 SCK, GP3 = SPI1 TX (MOSI), GP4 = CS1 (credits display), GP5 = CS2 (selection display)
- All other GPIOs unchanged (GP12 upward)

RSET calculation for MAX7219: RSET = 40kΩ × (40V / Vseg − 1) × (1/Iseg)
For 15 mA: RSET ≈ 14.7kΩ → use 15kΩ

```
Pico GP2 (SPI1 SCK)  ──── U3 CLK (pin 13), U4 CLK (pin 13)
Pico GP3 (SPI1 MOSI) ──── U3 DIN (pin 1)
                          U3 DOUT (pin 24) ──── U4 DIN (pin 1)   ← daisy-chain
Pico GP4 (CS1)       ──── U3 /LOAD (pin 12)
Pico GP5 (CS2)       ──── U4 /LOAD (pin 12)

U3 (MAX7219, credits display — 2 digits, DIG0/DIG1 used):
  RSET (pin 18)      ──── R_SET3 (15kΩ) ──── +5V
  V+ (pin 19)        ──── +5V ──── C_MAX3 (100nF) to GND
  GND (pins 4, 9)    ──── GND
  DIG0-DIG1 (pins 2,11)  ──── digit 0, digit 1 common cathodes
  SEG A-G, DP (pins 14,16,20,23,21,15,17,22) ──── display segment anodes

U4 (MAX7219, selection display — 3 digits, DIG0/DIG1/DIG2 used):
  (same as U3 but drives 3 digit positions)
```

**Displays: common-cathode 7-segment, 0.56" red, 5 individual digits**
(e.g. Kingbright SA56-11EWA or HDSP-5501 or any standard 0.56" common-cathode)

---

## Block 4 — Status LEDs (on-board)

Directly driven from RP2040 at 3.3 V. Each GPIO can source 12 mA.

```
GP12 ──── R_NOW   (150Ω) ──── LED_NOW   anode ; LED_NOW   cathode ──── GND
GP13 ──── R_YOUR  (150Ω) ──── LED_YOUR  anode ; LED_YOUR  cathode ──── GND
GP14 ──── R_RESET (150Ω) ──── LED_RESET anode ; LED_RESET cathode ──── GND
GP15 ──── R_ADD   (150Ω) ──── LED_ADD   anode ; LED_ADD   cathode ──── GND
```

Current: (3.3 − 2.0) / 150 = 8.7 mA per LED (within 12 mA GPIO limit).

For driving the jukebox panel lamps (if higher current/voltage), add NPN transistor
buffers (BC547) in the same manner as Block 6.

---

## Block 5 — Inputs

All inputs are active LOW from the mechanism (HAL inverts). 3.3 V GPIO with pull-up.

### Coin input — J_COIN (2-pin JST-XH 2.5mm)
```
J_COIN pin 1 (+)  ──── not connected (switch is unpowered, just a contact closure)
J_COIN pin 2 (SW) ──┬──── R_COIN (10kΩ) ──── 3V3
                    ├──── C_COIN (100nF) ──── GND   (debounce filter)
                    └──── GP16
```

### Keyboard rows — J_KBD (5-pin JST-XH 2.5mm: GND + KBD1-3 + spare)
```
J_KBD pin 1 (GND)  ──── GND
J_KBD pin 2 (KBD1) ──┬──── R_K1 (10kΩ) ──── 3V3 ; C_K1 (100nF) ──── GND ; GP17
J_KBD pin 3 (KBD2) ──┬──── R_K2 (10kΩ) ──── 3V3 ; C_K2 (100nF) ──── GND ; GP18
J_KBD pin 4 (KBD3) ──┬──── R_K3 (10kΩ) ──── 3V3 ; C_K3 (100nF) ──── GND ; GP19
```
Keyboard column (grid) signals are shared with display output on J_DISP connectors.
Bring the 4 display grid lines (GRID1-4) also to a J_KBD_COL (4-pin) connector.

### Mechanism sensor inputs — J_MECH_IN (6-pin JST-XH 2.5mm)
```
J_MECH_IN pin 1 (GND)     ──── GND
J_MECH_IN pin 2 (SIDE)    ──┬──── R_SIDE (10kΩ) ──── 3V3 ; C_SIDE (100nF) ──── GND ; GP20
J_MECH_IN pin 3 (ENCODER)  ──┬──── R_ENC  (10kΩ) ──── 3V3 ; C_ENC  (100nF) ──── GND ; GP21
J_MECH_IN pin 4 (HOME)     ──┬──── R_HOME (10kΩ) ──── 3V3 ; C_HOME (100nF) ──── GND ; GP22
J_MECH_IN pin 5 (SCAN)     ──┬──── R_SCAN (10kΩ) ──── 3V3 ; C_SCAN (100nF) ──── GND ; GP26
J_MECH_IN pin 6 (+5V)      ──── +5V   (convenience power for sensor)
```

> **If mechanism signals are 5 V or 12 V:** add a voltage divider (10kΩ / 15kΩ)
> per input, or use PC817 optocouplers (see Appendix A).

---

## Block 6 — Mechanism Outputs

NPN open-collector driver, tolerant of whatever supply the mechanism uses (≤40 V, ≤600 mA).

### RUN output — J_RUN (3-pin: GND, OUT, +V_MECH)
```
GP27 ──── R_RUN_B (1kΩ) ──── Q_RUN (BC547 / 2N2222) base
                              Q_RUN emitter ──── GND
                              Q_RUN collector ──┬──── J_RUN pin 2 (OUT)
                                                └──── D_RUN cathode
                                                      D_RUN (1N4007) anode ──── J_RUN pin 3 (+V_MECH)
J_RUN pin 1 (GND) ──── GND
```

### PLAY output — J_PLAY (3-pin: GND, OUT, +V_MECH)
```
GP28 ──── R_PLAY_B (1kΩ) ──── Q_PLAY (BC547 / 2N2222) base
                               Q_PLAY emitter ──── GND
                               Q_PLAY collector ──┬──── J_PLAY pin 2 (OUT)
                                                  └──── D_PLAY cathode
                                                        D_PLAY (1N4007) anode ──── J_PLAY pin 3 (+V_MECH)
J_PLAY pin 1 (GND) ──── GND
```

+V_MECH is whatever the mechanism solenoid/relay uses (tie to +5V if mechanism is 5 V,
or bring in separately from the jukebox supply if it's 12 V).

---

## Block 7 — USB / Programming Header

Pico has its own micro-USB connector for flashing UF2 files.
No additional USB circuitry needed on this board.

Optional debug/serial 3-pin header (SWD / UART):
```
J_DEBUG pin 1: GND
J_DEBUG pin 2: GP0 (UART0 TX) — reassign in firmware if needed for debug UART
J_DEBUG pin 3: GP1 (UART0 RX)
```

---

## Appendix A — Optocoupler Input (PC817, for 5-12 V mechanism signals)

Replace each 10kΩ pull-up input with:
```
Mechanism signal (5-12V active high) ──── R_OC (1kΩ–3kΩ) ──── PC817 LED anode
                                                                 PC817 LED cathode ──── MECH GND
PC817 transistor collector ──┬──── R_PU (10kΩ) ──── 3V3
                              └──── GPIO
PC817 transistor emitter ──── GND (PCB ground)
```
For 5 V input: R_OC = 1.5kΩ → ILED = (5 − 1.2) / 1500 ≈ 2.5 mA ✓
For 12 V input: R_OC = 3.3kΩ → ILED = (12 − 1.2) / 3300 ≈ 3.3 mA ✓

---

## Appendix B — Firmware Update for MAX7219

The `hal_rp2040.c` display section needs to be replaced with SPI writes to the MAX7219.
The `SEG_TABLE` in `jukebox.c` must be updated to MAX7219's built-in BCD decode or
use no-decode mode (raw segment bitmask).

MAX7219 no-decode segment byte: bit 6=A, 5=B, 4=C, 3=D, 2=E, 1=F, 0=G, 7=DP
(Standard common-cathode mapping, segment ON = bit HIGH.)

Updated `SEG_TABLE` for MAX7219 no-decode mode:
```c
// bit pattern: .ABCDEFG (MSB to LSB, bit7=DP always 0)
static const uint8_t SEG_TABLE[16] = {
    0x7E, // 0: A,B,C,D,E,F
    0x30, // 1: B,C
    0x6D, // 2: A,B,D,E,G
    0x79, // 3: A,B,C,D,G
    0x33, // 4: B,C,F,G
    0x5B, // 5: A,C,D,F,G
    0x5F, // 6: A,C,D,E,F,G
    0x70, // 7: A,B,C
    0x7F, // 8: all
    0x7B, // 9: A,B,C,D,F,G
    0x00, // blank
    0x1F, // b
    0x4F, // E
    0x05, // r
    0x67, // 6/G
    0x01, // - (just G segment)
};
```
