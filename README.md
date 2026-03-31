# EasyCall — Da jeg fik en gammel Logitech-speakerphone til at ringe

## Det startede med en skuffe

Jeg fandt en Logitech EasyCall Speakerphone i en skuffe. Den er fra omkring 2008 —
dengang Skype var stort og Logitech lavede tilbehør til det. En trådløs
konference-speakerphone med touch-knapper: Answer, Hangup, Volume, Mute.
Flot design, god lyd, og helt ubrugelig i 2026 fordi ingen software understøtter den.

Jeg har en Raspberry Pi 5 der kører Asterisk PBX til hele husets telefoni.
Alle telefoner herhjemme er SIP-softphones — 1001 er stuen, 1002 er Alexander,
1003 er Line, 1004 er mig. Og så tænkte jeg: kan den gamle speakerphone ikke
bare blive en bordtelefon?

Det kunne den. Men det tog en aften og en del banden.

## Hvad jeg endte med

Speakerphonen sidder nu på mit skrivebord, tilsluttet RPi'en via USB.
Når nogen ringer til extension 1007, lyser den blå ring op og ringetonen
spiller i højttaleren. Jeg trykker Answer-knappen, og samtalen kører —
full duplex, fin lydkvalitet, ingen forsinkelse.

**Answer** — besvarer opkaldet.
**Hangup** — lægger på.
**Volume op/ned** — justerer højttaleren.
**Mute** — slår mikrofonen fra.

Ingen skærm. Ingen app. Bare en speakerphone der virker som en telefon.

## Hvad der kører under motorhjelmen

Tre ting samarbejder:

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

**baresip** er den egentlige SIP-telefon. Den registrerer sig som extension 1007
på min Asterisk og håndterer mikrofon og højttaler direkte via ALSA. Headless,
ingen GUI, bruger under 10 MB RAM. Det tog et stykke tid at få den konfigureret —
den ville ikke registrere sig, så var der port-konflikt med Asterisk, og til sidst
var der ingen lyd fordi `direct_media` stod til `yes`. De fejl er dokumenteret
i [INSTALL.md](INSTALL.md) så du ikke laver dem.

**easycall_full.py** er min Python-daemon — limen der binder det hele sammen.
Den gør to ting på én gang: lytter på USB HID-data fra speakerphonens knapper,
og holder en live-forbindelse til Asterisk Manager Interface så den ved hvornår
nogen ringer. Tryk Answer → den sender `accept` til baresip. Tryk Hangup → den
lægger på via baresip og AMI. Indgående opkald → den starter ringetone-loop i
højttaleren.

**Asterisk** er min PBX. Den aner ikke at der sidder en genbrugs-speakerphone
i den anden ende. Den ser bare en SIP-endpoint.

## Det svære: at finde knapperne

Lyden var nem. Linux genkender EasyCall som et standard USB-lydkort. Plug and play.
Knapperne var en helt anden sag.

Speakerphonen har en trådløs RF-receiver (046d:c51c) der sender HID-reports
over USB. Linux ser den som keyboard + mouse, men knaptrykkene mapper til ingenting
brugbart. Jeg måtte reverse-engineere protokollen.

Jeg kørte `sudo usbhid-dump -m 046d:c51c -e stream` og trykkede på alle knapperne
mens jeg noterede hex-output. Det viste sig at være pænt simpelt:

| Hvad jeg trykkede | Hvad USB'en sendte |
|-------------------|--------------------|
| Answer | `03 31 10 00 00` |
| Hangup | `03 32 10 00 00` |
| Volume Up | `03 E9 00 00 00` |
| Volume Down | `03 EA 00 00 00` |
| Mute | `03 38 10 00 00` |
| (slap knappen) | `03 00 00 00 00` |

Fem bytes. Report ID, Usage ID, en flag-byte der fortæller om det er Telephony
eller Consumer usage page, og to null-bytes. Elegant, faktisk.

Men så løb jeg ind i den rigtige fælde: `usbhid-dump` claimer USB-interfacet
eksklusivt via libusb. Hvis processen dør uden at rydde op — og det gør den,
f.eks. ved systemd restart — sidder interfacet **låst**. Kernel HID-driveren
kan ikke binde, en ny `usbhid-dump` kan ikke claime, og `fuser` viser en
zombie-proces der holder fat.

Løsningen var at dræbe processen, force-unbind USB-enheden fra `usbfs` driveren,
og lade kernel re-enumerate. Tre kommandoer, men det tog mig et par timer at
finde ud af hvad der var galt. Alt det er dokumenteret i installationsguiden nu.

## Hardwaren

| Enhed | USB ID | Hvad den gør |
|-------|--------|-------------|
| EasyCall Speakerphone | `046d:0a06` | Mikrofon + højttaler |
| VoIP USB Dual RF Receiver | `046d:c51c` | Trådløs modtager for knapperne |

Speakerphonen kører 16/24-bit, op til 48 kHz, med en mixer der har volume,
bass, treble, AGC og bass boost. Overraskende god lydkvalitet for en enhed
der er næsten 20 år gammel.

## Repo-oversigt

| Fil | Hvad den gør |
|-----|-------------|
| `easycall_full.py` | Hoved-daemon: HID-knapper, AMI-tracking, baresip-styring, ringetone |
| `config/baresip/config` | baresip config — ALSA, codecs, ctrl_tcp port |
| `config/baresip/accounts` | SIP-konto template |
| `config/baresip.service` | systemd unit for baresip |
| `config/easycall.service` | systemd unit for knap-daemon |
| `config/asound.conf` | ALSA — sætter EasyCall som default lydkort |
| `config/console.conf` | Asterisk chan_console config |
| `config/90-easycall.rules` | udev-regel så card-nummeret ikke skifter ved reboot |

## Vil du prøve det selv?

[INSTALL.md](INSTALL.md) har hele guiden, trin for trin. Inklusiv alle de fejl
jeg lavede så du kan springe dem over.

[MODS.md](MODS.md) har ideer til at tage det videre: knap-remapping, long-press,
hardware LED-hack, DTMF, audio-profiler og walkie-talkie mode.

## English version

Looking for the English version? See [easycall-en](https://github.com/brunoclausen/easycall-en).

## Licens

MIT
