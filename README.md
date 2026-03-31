# EasyCall - Logitech Speakerphone til Asterisk PBX

**Logitech EasyCall Speakerphone (046d:0a06)** konfigureret som hardware-telefon
på en Raspberry Pi 5 med Asterisk PBX, baresip SIP-klient og Home Assistant voice satellite.

## Hvad er det?

En trådløs USB-speakerphone fra Logitech med tilhørende **VoIP USB Dual RF Receiver (046d:c51c)**
som giver fysiske knapper: **Answer**, **Hangup**, **Volume +/-** og **Mute**.

Systemet gør speakerphonen til en komplet SIP-telefon der:

- Ringer ved indgående opkald (afspiller ringetone via ALSA)
- Besvarer/afslutter opkald med de fysiske knapper
- Styrer volume og mute direkte på hardwaren
- Tracker opkaldsstatus via Asterisk Manager Interface (AMI)
- Fungerer som Wyoming voice satellite for Home Assistant

## Hardware

| Enhed | USB ID | Funktion |
|-------|--------|----------|
| EasyCall Speakerphone | `046d:0a06` | Mikrofon + højttaler (USB Audio Class) |
| VoIP USB Dual RF Receiver | `046d:c51c` | Trådløs HID-modtager for call-knapper |

**Audio specs:**
- Playback: S16_LE / S24_3LE, stereo/mono, 6400-48000 Hz continuous
- Capture: S16_LE, mono, 6400-48000 Hz continuous
- Mixer: Speaker volume, Mic capture, Bass/Treble, AGC, Bass Boost

## Arkitektur

```
┌─────────────────────────┐
│  Logitech EasyCall      │
│  Speakerphone + Remote  │
└──────┬──────┬───────────┘
       │USB   │USB
┌──────┴──────┴───────────────────────────┐
│  Raspberry Pi 5 (192.168.1.2)           │
│                                         │
│  ┌─────────────┐  ┌──────────────────┐  │
│  │ easycall.py  │  │ baresip (ext1007)│  │
│  │ HID→AMI/SIP │──│ SIP softphone    │  │
│  └──────┬──────┘  └────────┬─────────┘  │
│         │                  │             │
│  ┌──────┴──────────────────┴──────────┐  │
│  │  Asterisk PBX (PJSIP)             │  │
│  │  AMI: localhost:5038               │  │
│  └────────────────────────────────────┘  │
│                                         │
│  ┌────────────────────────────────────┐  │
│  │  Wyoming Satellite (Docker)        │  │
│  │  → Home Assistant Voice Assistant  │  │
│  └────────────────────────────────────┘  │
└─────────────────────────────────────────┘
```

## Filer

| Fil | Beskrivelse |
|-----|-------------|
| `easycall_full.py` | Hoved-daemon: HID-listener, AMI-klient, baresip-styring |
| `ha_trigger.py` | Home Assistant assist satellite trigger |
| `docker-compose.yml` | Wyoming satellite container |
| `config/asound.conf` | ALSA default device config |
| `config/console.conf` | Asterisk chan_console config |
| `config/90-easycall.rules` | udev-regel for stabil ALSA card-nummer |
| `config/easycall.service` | systemd service unit |

## Hurtig-installation

Se [INSTALL.md](INSTALL.md) for detaljeret vejledning.

## Mods og hacks

Se [MODS.md](MODS.md) for tips om at hacke og tilpasse EasyCall-setupet.

## Licens

MIT
