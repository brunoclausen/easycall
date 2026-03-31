# Mods og Hacks - Logitech EasyCall Speakerphone

Tips, tricks og hacks til at få mere ud af din EasyCall speakerphone.

## Hardware-oversigt

Logitech EasyCall er et **discontinued** produkt fra ca. 2008-2012, designet til Skype.
Det består af to USB-enheder:

- **Speakerphone (046d:0a06):** Full-duplex USB Audio Class device med højttaler og mikrofon.
  Støtter 6.4-48kHz sample rates, 16/24-bit, stereo playback og mono capture.
- **VoIP USB Dual RF Receiver (046d:c51c):** 2.4GHz trådløs HID-modtager.
  Modtager knaptrykk fra speakerphonens touch-panel og sender dem som USB HID reports.

Begge enheder bruger standard USB-klasser (Audio + HID), så de virker **driverless** på Linux.

## HID Protocol Reverse Engineering

### Rå HID-data

RF-receiveren sender 5-byte HID reports. Format:

```
Byte 0: Report ID (altid 0x03)
Byte 1: Usage ID (knap-kode)
Byte 2: Flags/modifier
Byte 3-4: Altid 0x00
```

### Kendte HID Usage IDs

| Byte 1-2 | USB HID Usage | Handling |
|----------|---------------|----------|
| `31 10` | Telephony: Flash Hook | Answer/Accept opkald |
| `32 10` | Telephony: Drop | Hangup/Afslut opkald |
| `E9 00` | Consumer: Volume Increment | Volume op |
| `EA 00` | Consumer: Volume Decrement | Volume ned |
| `38 10` | Telephony: Phone Mute | Mute mikrofon |
| `00 00` | (ingen) | Release / knap sluppet |

Flag-byte `0x10` indikerer Telephony Usage Page (0x0B), mens `0x00` er Consumer Usage Page (0x0C).

### Aflæsning af HID-data

```bash
# Metode 1: usbhid-dump (kræver root, claimer USB-interface)
sudo usbhid-dump -m 046d:c51c -e stream

# Metode 2: evtest (hvis enheden er bundet til usbhid-driveren)
sudo evtest /dev/input/eventX

# Metode 3: Raw hidraw (hvis hidraw-device eksisterer)
sudo xxd /dev/hidraw0
```

**OBS:** `usbhid-dump` bruger libusb og claimer USB-interfacet eksklusivt.
Det betyder at kernel HID-driveren (usbhid) ikke kan binde enheden samtidigt.
Scriptet `easycall_full.py` starter `usbhid-dump` som subprocess og holder det kørende.

## Mod 1: Tilpas knap-handlinger

Rediger `BUTTONS` og `ACTIONS` i `easycall_full.py`:

```python
# Eksempel: ANSWER-knap starter intercom i stedet
def do_intercom():
    """Ring direkte til køkken-højttaleren"""
    subprocess.run([
        "sudo", "/usr/sbin/asterisk", "-rx",
        "channel originate PJSIP/1001 application Playback beep"
    ])

ACTIONS["ANSWER"] = do_intercom
```

### Ideer til knap-remapping

| Knap | Standard | Alternativ idé |
|------|----------|---------------|
| Answer | Besvar opkald | Start intercom / Ring specifikt nummer |
| Hangup | Læg på | Aktiver DND (Do Not Disturb) |
| Mute | Mute mic | Toggle speaker + mic (fuld mute) |
| Vol+ (langt tryk) | Volume op | Skift til næste audio-profil |
| Vol- (langt tryk) | Volume ned | Ring fast nummer / speed dial |

### Implementer langt-tryk

```python
_press_times = {}

def dispatch(action):
    global _last_action
    now = time.time()

    if action == "RELEASE":
        for btn, press_time in list(_press_times.items()):
            held = now - press_time
            if held > 1.5:
                log(f"LONG PRESS: {btn} ({held:.1f}s)")
                handle_long_press(btn)
            else:
                handle_short_press(btn)
        _press_times.clear()
        return

    if now - _last_action < DEBOUNCE_SEC:
        return
    _last_action = now
    _press_times[action] = now

def handle_long_press(action):
    if action == "VOL_UP":
        # Skift audio-profil
        pass
    elif action == "VOL_DOWN":
        # Speed dial
        subprocess.run([
            "sudo", "/usr/sbin/asterisk", "-rx",
            "channel originate Console/easycall extension 1001@from-internal"
        ])

def handle_short_press(action):
    fn = ACTIONS.get(action)
    if fn:
        fn()
```

## Mod 2: LED-feedback (hardware hack)

EasyCall har en blå LED-ring der normalt styres af firmwaren.
Den kan **ikke** styres via software (ingen HID output reports for LED).

**Hardware-hack:** Lod en transistor på LED-forsyningen og styr den via GPIO:

1. Åbn speakerphone-kabinettet (4 skruer under gummifødder)
2. Find LED-anoden på PCB'et
3. Afbryd original forsyning, tilslut en NPN transistor (base via 1kΩ til RPi GPIO)
4. Styr GPIO fra Python:

```python
import RPi.GPIO as GPIO
LED_PIN = 17
GPIO.setmode(GPIO.BCM)
GPIO.setup(LED_PIN, GPIO.OUT)

def led_on():  GPIO.output(LED_PIN, True)
def led_off(): GPIO.output(LED_PIN, False)
```

## Mod 3: DTMF via knapper

Tilføj DTMF-tone afsendelse under aktive opkald:

```python
def send_dtmf(digit):
    """Send DTMF via AMI under aktivt opkald"""
    channels = [c for c in active_channels if MY_EXTENSION in c]
    for ch in channels:
        ami._send(
            f"Action: PlayDTMF\r\n"
            f"Channel: {ch}\r\n"
            f"Digit: {digit}\r\n\r\n"
        )
```

## Mod 4: Multiroom audio

Brug EasyCall som multiroom-højttaler med Snapcast:

```bash
# Installer Snapclient
sudo apt install snapclient

# Konfigurer til at bruge EasyCall
sudo tee /etc/default/snapclient << 'EOF'
SNAPCLIENT_OPTS="-s Speakerphone --hostID easycall"
EOF

sudo systemctl enable snapclient
```

## Mod 5: Walkie-talkie mode

Push-to-talk mellem to EasyCall-enheder (eller EasyCall + mobiltelefon):

```python
def do_ptt():
    """Push-to-talk: Hold MUTE for at tale"""
    # Originate opkald til den anden enhed
    subprocess.run([
        "sudo", "/usr/sbin/asterisk", "-rx",
        "channel originate PJSIP/1001 application MixMonitor(/tmp/ptt.wav)"
    ])
```

## Mod 6: Conference bridge knap

Brug ANSWER-knappen til at joine en permanent conference:

```python
def do_conference():
    """Join conference room 100"""
    subprocess.run([
        "sudo", "/usr/sbin/asterisk", "-rx",
        "channel originate Console/easycall extension 100@conferences"
    ])
```

## Mixer-tweaks for bedre lydkvalitet

### Optimal VoIP-profil

```bash
# Klarere tale, mindre baggrundsstøj
amixer -c 2 sset 'Speaker' 65%
amixer -c 2 sset 'Mic' 85% cap
amixer -c 2 sset 'Auto Gain Control' on
amixer -c 2 sset 'Bass Boost' off
amixer -c 2 sset 'Bass' 40%
amixer -c 2 sset 'Treble' 65%
```

### Musik/media-profil

```bash
# Mere bass, højere volume
amixer -c 2 sset 'Speaker' 85%
amixer -c 2 sset 'Bass Boost' on
amixer -c 2 sset 'Bass' 70%
amixer -c 2 sset 'Treble' 50%
```

### Script til profilskift

```bash
#!/bin/bash
# /opt/easycall/audio-profile.sh
case "$1" in
  voip)
    amixer -c 2 sset 'Speaker' 65% -q
    amixer -c 2 sset 'Bass Boost' off -q
    amixer -c 2 sset 'Bass' 40% -q
    amixer -c 2 sset 'Treble' 65% -q
    echo "VoIP profil aktiveret"
    ;;
  music)
    amixer -c 2 sset 'Speaker' 85% -q
    amixer -c 2 sset 'Bass Boost' on -q
    amixer -c 2 sset 'Bass' 70% -q
    amixer -c 2 sset 'Treble' 50% -q
    echo "Musik profil aktiveret"
    ;;
esac
```

## Sikkerhed

- `easycall_full.py` kører som root (nødvendigt for `usbhid-dump`). Overvej at begrænse med en dedicated user + udev-rettigheder.
- AMI-credentials er hardcoded — brug environment variables eller en config-fil i produktion.
- Log-filen (`/var/log/easycall.log`) roteres ikke automatisk. Tilføj logrotate:

```bash
sudo tee /etc/logrotate.d/easycall << 'EOF'
/var/log/easycall.log {
    weekly
    rotate 4
    compress
    missingok
    notifempty
}
EOF
```

## Links

- [Logitech EasyCall product page (archived)](https://web.archive.org/web/2012/https://www.logitech.com/en-us/product/easycall-desktop)
- [USB HID Usage Tables (usb.org)](https://usb.org/document-library/hid-usage-tables-15)
- [baresip documentation](https://github.com/baresip/baresip)
- [Asterisk AMI documentation](https://docs.asterisk.org/Configuration/Interfaces/Asterisk-Manager-Interface-AMI/)
