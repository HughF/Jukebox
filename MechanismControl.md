# Testing Mechanism Control

See also: [Description of Hardware](PicHardware.md)

This document describes how to control the jukebox mechanism by directly interfacing with its integrated circuit pins.

## Key Control Pins

| Pin | Function | Direction |
|-----|----------|-----------|
| 15 | Power | — |
| 21 | Ground | — |
| 1 | Side indicator (alternates A/B) | Input |
| 3 | Carousel status | Input |
| 4 | Encoder pulses (one per record slot) | Input |
| 19 | Play trigger | Output |
| 20 | Run (carousel rotation) | Output |
| 26 | Home sensor | Input |

## Basic Operating Sequence

1. Wait for the home signal (pin 26).
2. Take pin 20 high until the home signal clears.
3. Count pulses on pin 4 until the correct record position is reached.
4. Pulse pin 19 to trigger playback.

## Notes

- Pin 1 alternates to indicate which side of the record will play (A or B).
- If the wrong side is selected, the carousel must complete another full rotation to come back around.
- PORTC pins 0–3 on the PIC receive these signals through inverting logic (high voltage on the mechanism = low on the PIC).
- PORTD pins 0–1 drive the mechanism outputs (RUN and STOP respectively).
