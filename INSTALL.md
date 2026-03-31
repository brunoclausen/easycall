# Installation og Setup

Komplet guide til at sætte Logitech EasyCall Speakerphone op som SIP-telefon
på en Raspberry Pi med Asterisk PBX.

## Forudsætninger

- Raspberry Pi (testet på RPi5 med Debian/aarch64)
- Asterisk PBX med PJSIP (testet med certified-22.8-cert1)
- baresip SIP-klient registreret som en PJSIP-endpoint
- Logitech EasyCall Speakerphone + VoIP USB Dual RF Receiver
- Python 3

### Nødvendige pakker

```bash
sudo apt install alsa-utils sox evtest usbhid-dump
```

## Trin 1: Tilslut USB-enheder

Tilslut både speakerphone og RF-receiver. Verificer:

```bash
lsusb | grep Logitech
# Bus 003 Device 004: ID 046d:0a06 Logitech, Inc. EasyCall Speakerphone
# Bus 003 Device 003: ID 046d:c51c Logitech, Inc. VoIP USB Dual RF Receiver

aplay -l | grep Speakerphone
# card 2: Speakerphone [EasyCall Speakerphone], device 0: USB Audio [USB Audio]
```

## Trin 2: ALSA-konfiguration

Sæt EasyCall som standard-lydkort:

```bash
sudo tee /etc/asound.conf << 'EOF'
defaults.pcm.card 2
defaults.ctl.card 2

pcm.!default {
    type plug
    slave.pcm "hw:2,0"
}

ctl.!default {
    type hw
    card 2
}
EOF
```

### udev-regel for stabilt card-nummer

USB-enheder kan skifte card-nummer ved genstart. Fix med udev:

```bash
sudo tee /etc/udev/rules.d/90-easycall.rules << 'EOF'
# Logitech EasyCall Speakerphone - fast ALSA card nummer
SUBSYSTEM=="sound", ATTR{id}=="Speakerphone", ATTR{number}="2"
# Sørg for at asterisk-bruger har adgang
SUBSYSTEM=="sound", ATTR{id}=="Speakerphone", GROUP="audio", MODE="0660"
EOF

sudo udevadm control --reload-rules
```

## Trin 3: Mixer-indstillinger

Optimale VoIP-indstillinger:

```bash
# Højttaler volume (70% ~ -10dB, godt udgangspunkt)
amixer -c 2 sset 'Speaker' 70% on

# Mikrofon capture (80% ~ 26dB gain)
amixer -c 2 sset 'Mic' 80% cap

# Auto Gain Control - anbefales til VoIP
amixer -c 2 sset 'Auto Gain Control' on

# Bass Boost - slå fra for klarere tale
amixer -c 2 sset 'Bass Boost' off

# Equalizer
amixer -c 2 sset 'Bass' 50%
amixer -c 2 sset 'Treble' 60%
```

### Gem mixer-indstillinger persistent

```bash
sudo alsactl store 2
```

### Test audio

```bash
# Test højttaler (440Hz tone)
speaker-test -c 2 -D hw:2,0 -t sine -f 440 -l 1 -p 2

# Optag og afspil (mikrofontest)
arecord -D hw:2,0 -f S16_LE -r 16000 -c 1 -d 3 /tmp/test.wav
aplay -D hw:2,0 /tmp/test.wav

# Test via Asterisk
sudo /usr/sbin/asterisk -rx "channel originate Console/easycall application Playback tt-monkeys"
```

## Trin 4: Asterisk chan_console

Konfigurer Asterisk til at bruge EasyCall som en console-kanal:

```bash
sudo tee /etc/asterisk/console.conf << 'EOF'
[general]
autoanswer = yes
context = from-internal
extension = s

[easycall]
input_device = default
output_device = default
autoanswer = yes
context = from-internal
extension = s
callerid = EasyCall <1007>
language = da
active = yes
EOF

# Genindlæs
sudo /usr/sbin/asterisk -rx "module reload chan_console.so"

# Verificer
sudo /usr/sbin/asterisk -rx "console list available"
# Skal vise: EasyCall Speakerphone: USB Audio (hw:2,0)

sudo /usr/sbin/asterisk -rx "console list devices"
# Skal vise: easycall med Input/Output: default
```

**Vigtigt:** Asterisk-brugeren skal være i `audio`-gruppen:

```bash
sudo usermod -aG audio asterisk
```

## Trin 5: HID-knapper (easycall_full.py)

### Hvordan knapperne virker

RF-receiveren (046d:c51c) sender HID-reports via USB. Vi aflæser dem med `usbhid-dump`:

```bash
sudo usbhid-dump -m 046d:c51c -e stream
```

Knap-mapping:

| HID Data | Knap |
|----------|------|
| `03 31 10 00 00` | Answer/Accept |
| `03 32 10 00 00` | Hangup/Reject |
| `03 E9 00 00 00` | Volume Up |
| `03 EA 00 00 00` | Volume Down |
| `03 38 10 00 00` | Mute |
| `03 00 00 00 00` | Release (knap sluppet) |

### Installer daemon

```bash
sudo mkdir -p /opt/easycall
sudo cp easycall_full.py /opt/easycall/
sudo cp config/easycall.service /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable easycall
sudo systemctl start easycall

# Check log
journalctl -u easycall -f
# Eller: tail -f /var/log/easycall.log
```

### Konfiguration i scriptet

Rediger toppen af `easycall_full.py`:

```python
BARESIP_HOST   = "127.0.0.1"    # baresip netcat interface
BARESIP_PORT   = 4444
AMI_HOST       = "127.0.0.1"    # Asterisk Manager Interface
AMI_PORT       = 5038
AMI_USER       = "admin"
AMI_SECRET     = "din-ami-secret"
MY_EXTENSION   = "1007"          # Den PJSIP-extension baresip bruger
```

## Trin 6 (valgfrit): Wyoming Voice Satellite

Brug EasyCall som Home Assistant voice assistant:

```bash
cp docker-compose.yml /opt/easycall/
cd /opt/easycall
docker compose up -d
```

Tilføj derefter satellite i Home Assistant under **Settings → Devices → Add Integration → Wyoming Protocol**.

URI: `tcp://192.168.1.2:10700`

## Fejlfinding

### chan_console ser ikke enheden

```bash
# Genindlæs modulet (unload + load)
sudo /usr/sbin/asterisk -rx "module unload chan_console.so"
sudo /usr/sbin/asterisk -rx "module load chan_console.so"
```

### usbhid-dump fejler med "Failed to claim: Resource busy"

En anden proces bruger USB-interfacet:

```bash
sudo fuser -v /dev/bus/usb/003/003
# Dræb den blokerende proces
sudo kill <pid>
```

### Intet card 2

```bash
cat /proc/asound/cards
# Hvis Speakerphone ikke er der, check USB-forbindelse:
dmesg | tail -20
```

### Knapper reagerer ikke

1. Check at servicen kører: `systemctl status easycall`
2. Check loggen: `tail -f /var/log/easycall.log`
3. Test HID manuelt: `sudo usbhid-dump -m 046d:c51c -e stream`
4. Check at baresip kører og lytter på port 4444
