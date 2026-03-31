# EasyCall — Da en glemt Logitech-speakerphone blev til en rigtig telefon

## En speakerphone uden software

Logitech EasyCall Speakerphone var engang en Skype-tilbehørsenhed. Den blev solgt
omkring 2008-2012 som en trådløs konference-speakerphone med touch-knapper til at
besvare og afvise opkald. Så stoppede Logitech produktionen, Skype blev købt af
Microsoft, og EasyCall endte i skuffer og på loppemarker.

Men hardwaren er faktisk rigtig god. En full-duplex højttaler med mikrofon, trådløse
call-knapper via en USB RF-receiver, og det hele virker driverless på Linux som
standard USB Audio + USB HID. Der er bare ét problem: ingen software bruger den
længere.

Det projekt løser det.

## Hvad den kan nu

En Raspberry Pi 5 med Asterisk PBX, en Python-daemon og en headless SIP-klient
gør EasyCall til en komplet bordtelefon:

**Tryk Answer** — speakerphonen besvarer det indgående opkald.
**Tryk Hangup** — opkaldet afsluttes.
**Volume op/ned** — justerer højttaleren i realtid.
**Mute** — slår mikrofonen fra.

Når nogen ringer, starter en ringetone automatisk i højttaleren. Når opkaldet
besvares, stopper ringetonen og lyden skifter til samtale. Det hele sker via
fysiske knapper — ingen skærm, ingen app, ingen browser.

## Hvordan det hænger sammen

Systemet består af tre dele der samarbejder:

```
┌─────────────────────────┐
│  Logitech EasyCall      │
│  Speakerphone + Remote  │
└──────┬──────┬───────────┘
       │USB   │USB
┌──────┴──────┴───────────────────────────┐
│  Raspberry Pi 5                         │
│                                         │
│  ┌─────────────┐  ┌──────────────────┐  │
│  │ easycall.py  │  │ baresip (ext1007)│  │
│  │ HID→AMI/SIP │──│ SIP softphone    │  │
│  └──────┬──────┘  └────────┬─────────┘  │
│         │                  │             │
│  ┌──────┴──────────────────┴──────────┐  │
│  │  Asterisk PBX (PJSIP)             │  │
│  └────────────────────────────────────┘  │
└─────────────────────────────────────────┘
```

**baresip** er en letvægts SIP-klient der registrerer sig som extension 1007 på
Asterisk. Den håndterer selve lyden — mikrofon og højttaler — direkte via ALSA.
Ingen PulseAudio, ingen latency-lag.

**easycall_full.py** er limen. En Python-daemon der gør to ting samtidig:
den lytter på USB HID-data fra speakerphonens trådløse knapper, og den holder
en live-forbindelse til Asterisk Manager Interface for at vide hvornår telefonen
ringer. Når du trykker Answer, sender den kommandoen til baresip. Når du trykker
Hangup, lægger den på via både baresip og AMI.

**Asterisk** er PBX'en der router opkald. Den ved ikke at der sidder en
speakerphone i den anden ende — den ser bare en SIP-endpoint der registrerer
sig som 1007.

## Den svære del: knapperne

Audio var nemt. Linux genkender EasyCall som et standard USB-lydkort fra dag ét.
Knapperne var en anden historie.

RF-receiveren (046d:c51c) sender USB HID-reports når du trykker på speakerphonens
touch-panel. Men Linux mapper dem til keyboard/mouse-events der ikke giver mening
for VoIP. Løsningen var at aflæse rå HID-data med `usbhid-dump` og reverse-engineere
protokollen:

| HID-data | Knap |
|----------|------|
| `03 31 10 00 00` | Answer (Telephony: Flash Hook) |
| `03 32 10 00 00` | Hangup (Telephony: Drop) |
| `03 E9 00 00 00` | Volume Up (Consumer: Vol+) |
| `03 EA 00 00 00` | Volume Down (Consumer: Vol-) |
| `03 38 10 00 00` | Mute (Telephony: Phone Mute) |

Fem bytes per knaptryk. Report ID, Usage ID, Usage Page flag, og to null-bytes.
Simpelt nok — når man ved hvad man kigger efter.

Den rigtige fælde var driver-konflikten. `usbhid-dump` bruger libusb og claimer
USB-interfacet eksklusivt. Hvis processen crasher uden at release, sidder interfacet
låst i kernel-driverens `usbfs` og hverken en ny `usbhid-dump` eller kernel HID-driveren
kan tilgå det. Fix: dræb zombie-processen, force-unbind USB-enheden, rebind. Det
tog et par timer at finde ud af.

## Hardware

| Enhed | USB ID | Rolle |
|-------|--------|-------|
| EasyCall Speakerphone | `046d:0a06` | Mikrofon + højttaler (USB Audio Class) |
| VoIP USB Dual RF Receiver | `046d:c51c` | Trådløs modtager for call-knapper (USB HID) |

Speakerphonen understøtter 16/24-bit audio, mono capture og stereo playback,
med sample rates fra 6.4 til 48 kHz. Mixeren har volume, bass, treble, AGC
og bass boost. Mere end nok til VoIP.

## Filer i dette repo

| Fil | Hvad den gør |
|-----|-------------|
| `easycall_full.py` | Hoved-daemon: lytter på HID-knapper, styrer baresip, tracker opkald via AMI |
| `config/baresip/config` | baresip konfiguration — ALSA device, codecs, ctrl_tcp |
| `config/baresip/accounts` | SIP-konto template |
| `config/baresip.service` | systemd unit for baresip |
| `config/easycall.service` | systemd unit for knap-daemon |
| `config/asound.conf` | ALSA — sætter EasyCall som default lydkort |
| `config/console.conf` | Asterisk chan_console konfiguration |
| `config/90-easycall.rules` | udev-regel for stabilt ALSA card-nummer |

## Kom i gang

Se [INSTALL.md](INSTALL.md) for en trin-for-trin guide — fra `apt install` til
fungerende bordtelefon. Inkluderer alle de fejl vi lavede undervejs, så du slipper.

## Hacks og mods

Se [MODS.md](MODS.md) for ideer: knap-remapping, long-press detection, LED hardware-hack,
DTMF via knapper, audio-profiler, multiroom og walkie-talkie mode.

## Licens

MIT
