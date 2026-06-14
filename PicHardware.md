# Description of Hardware

See also: [Testing Mechanism Control](MechanismControl.md)

The board construction maintained the original form factor with repositioned connectors to preserve existing wiring. The original unit lacked a coin validation component, so that wiring loom was repurposed for logic board connections.

## Circuit Details

Power enters via a white connector (9.6V red wire, black ground) requiring conversion to 5V for the microcontroller. Both seven-segment displays and keyboard use multiplexing, requiring simultaneous activation of segment and grid lines. ULN2803A chips handle this switching with pull-up resistors.

The PIC's PORTC pins (0-3) receive inputs from the logic board through inverting logic (high voltage becomes low, low becomes high). PORTD pins 0-1 function as outputs to the logic board.

## Pin Configuration

| Port | Pin | Signal | Direction |
|------|-----|--------|-----------|
| PORTA | 0 | COIN | Input |
| PORTA | 1 | GRID1 | Output |
| PORTA | 2 | GRID2 | Output |
| PORTA | 3 | GRID4 | Output |
| PORTA | 4 | GRID3 | Output |
| PORTA | 5 | GRID5 | Output |
| PORTB | 0 | SEGD | Output |
| PORTB | 1 | SEGC | Output |
| PORTB | 2 | SEGG | Output |
| PORTB | 4 | SEGF | Output |
| PORTB | 5 | SEGE | Output |
| PORTB | 6 | SEGA | Output |
| PORTB | 7 | SEGB | Output |
| PORTC | 0 | SIDE | Input |
| PORTC | 1 | ENCODER | Input |
| PORTC | 2 | HOME | Input |
| PORTC | 3 | SCAN | Input |
| PORTC | 4 | B1 | Input |
| PORTC | 5 | DEBUG | Output |
| PORTD | 0 | RUN | Output |
| PORTD | 1 | STOP | Output |
| PORTD | 2 | B2 | Input |
| PORTD | 3 | B3 | Input |
| PORTD | 4 | NOWLED | Output |
| PORTD | 5 | YOURLED | Output |
| PORTD | 6 | RESETLED | Output |
| PORTD | 7 | ADDLED | Output |
| PORTE | 0 | KBD1 | Input |
| PORTE | 1 | KBD2 | Input |
| PORTE | 2 | KBD3 | Input |

## Notes

- The circuit is buildable without a PCB.
- There is some uncertainty about keyboard multiplex polarity — may require diode removal from the keyboard PCB during assembly.
- Uses [WLoader](https://www.voti.nl/wloader/) as bootloader.
