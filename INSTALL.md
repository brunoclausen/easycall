# Installation og Setup

Komplet guide til at sætte Logitech EasyCall Speakerphone op som SIP-telefon
på en Raspberry Pi med Asterisk PBX.

## Forudsætninger

- Raspberry Pi (testet på RPi5 med Debian/aarch64)
- Asterisk PBX med PJSIP (testet med certified-22.8-cert1)
- Logitech EasyCall Speakerphone + VoIP USB Dual RF Receiver
- Python 3

### Nødvendige pakker

```bash
sudo apt install alsa-utils sox evtest usbhid-dump baresip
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

## Trin 5: baresip — headless SIP-klient

baresip er den SIP-softphone der registrerer sig som extension 1007 på Asterisk
og håndterer selve lyden (mikrofon + højttaler) via ALSA. EasyCall-knapperne
styrer baresip via `ctrl_tcp`-modulet.

### Hvorfor baresip?

- Headless — kører som daemon uden GUI
- ALSA-support — bruger EasyCall direkte via `plughw:2,0`
- ctrl_tcp — fjernbetjening via TCP socket (JSON-netstring protocol)
- Letvægt — bruger <10MB RAM på RPi

### Installer baresip

```bash
sudo apt install baresip
# Installerer: baresip-core, baresip-ffmpeg, codecs, m.m.
# Version: 1.1.0-3 (Debian Trixie)
```

### PJSIP endpoint i Asterisk

Først skal der oprettes en PJSIP-endpoint til baresip. Tilføj til
`/etc/asterisk/pjsip_custom_users.conf` (eller den fil du bruger til endpoints):

```ini
[1007]
type=endpoint
context=internal
transport=transport-udp
auth=auth1007
aors=1007
callerid="RPi3 Phone" <1007>
disallow=all
allow=alaw,ulaw,g722,opus
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
deny=0.0.0.0/0.0.0.0
permit=192.168.1.0/24

[auth1007]
type=auth
auth_type=userpass
username=1007
password=DIN_SIKRE_PASSWORD

[1007]
type=aor
max_contacts=5
remove_existing=yes
qualify_frequency=60
```

Genindlæs:

```bash
sudo /usr/sbin/asterisk -rx "pjsip reload"
```

### Konfigurer baresip

Opret config-mappe og filer:

```bash
sudo mkdir -p /etc/baresip
```

**`/etc/baresip/accounts`** — SIP-konto:

```
<sip:1007@192.168.1.2>;auth_pass=DIN_SIKRE_PASSWORD;regint=60;outbound=sip:192.168.1.2:5060;
```

**`/etc/baresip/config`** — hovedkonfiguration:

```ini
# SIP — brug port 5090 så den ikke konflikter med Asterisk på 5060
sip_listen              0.0.0.0:5090

# Lyd — EasyCall Speakerphone (ALSA card 2)
audio_player            alsa,plughw:2,0
audio_source            alsa,plughw:2,0
audio_alert             alsa,plughw:Speakerphone

# Module path
module_path             /usr/lib/baresip/modules

# Modules
module                  alsa.so
module                  g711.so
module                  opus.so
module                  srtp.so
module                  account.so
module                  ctrl_tcp.so
module                  menu.so
module                  aufile.so

# ctrl_tcp — lytter kun på localhost, port 4444
# EasyCall-daemon bruger denne til at sende /accept og /hangup
ctrl_tcp_listen         127.0.0.1:4444

# Ringetone (afspilles via audio_alert device)
ring_tone               /usr/share/baresip/ring.wav
```

**Vigtige valg i konfigurationen:**

| Indstilling | Værdi | Hvorfor |
|-------------|-------|---------|
| `sip_listen 0.0.0.0:5090` | Port 5090 | Undgå konflikt med Asterisk (5060) |
| `audio_player alsa,plughw:2,0` | Card 2 | EasyCall speakerphone |
| `audio_source alsa,plughw:2,0` | Card 2 | EasyCall mikrofon |
| `ctrl_tcp_listen 127.0.0.1:4444` | Localhost only | Sikkerhed — kun lokal adgang |
| `module alsa.so` | ALSA driver | Direkte hardware-adgang, ingen PulseAudio |
| `module ctrl_tcp.so` | TCP kontrol | Tillader easycall.py at styre opkald |
| `module g711.so` + `opus.so` | Codecs | Standard VoIP codecs |

### Installer som systemd service

```bash
sudo tee /etc/systemd/system/baresip.service << 'EOF'
[Unit]
Description=Baresip SIP klient (EasyCall 1007)
After=network.target asterisk.service

[Service]
Type=simple
ExecStart=/usr/bin/baresip -f /etc/baresip
Restart=always
RestartSec=3
User=root

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable baresip
sudo systemctl start baresip
```

**Bemærk:** baresip kører som root fordi den skal have adgang til ALSA-enhederne.
Alternativt kan du køre den som en dedikeret bruger i `audio`-gruppen.

### Verificer registrering

```bash
# Check at baresip kører
systemctl status baresip

# Check at endpoint er registreret i Asterisk
sudo /usr/sbin/asterisk -rx "pjsip show endpoint 1007"
# Skal vise: Contact status "Avail"

# Test ctrl_tcp forbindelse
echo '{"command":"reginfo","params":""}' | nc -q1 127.0.0.1 4444
```

### Problemer vi stødte ind i (og løsninger)

#### Problem 1: baresip kunne ikke åbne ALSA-device

Første forsøg med `audio_player alsa,default` gav fejlen:

```
alsa: could not open default (No such file or directory)
```

**Årsag:** baresip kørte som root, men `/etc/asound.conf` pegede på card 2 som
endnu ikke var tilgængelig ved boot (USB-enheder initialiseres sent).

**Løsning:** Brug eksplicit device-navn i stedet for `default`:

```ini
audio_player            alsa,plughw:2,0
audio_source            alsa,plughw:2,0
```

`plughw` (i stedet for `hw`) giver automatisk sample rate conversion, så baresip
ikke fejler hvis den beder om en rate som enheden ikke understøtter direkte.

#### Problem 2: SIP-registrering fejlede

baresip startede men registrerede sig aldrig hos Asterisk:

```
ua: SIP register failed: 401 Unauthorized
```

**Årsag:** Password i `/etc/baresip/accounts` matchede ikke `auth_type=userpass`
i Asterisks `pjsip_custom_users.conf`. Formatet i baresip accounts-filen er
specielt — password angives som URI-parameter:

```
<sip:1007@192.168.1.2>;auth_pass=PASSWORD;regint=60;outbound=sip:192.168.1.2:5060;
```

**Løsning:** Sørg for at `auth_pass` i baresip matcher `password` i Asterisks
`[auth1007]`-sektion. Semikolon-separerede parametre, ingen mellemrum.

#### Problem 3: Port-konflikt med Asterisk

baresip default SIP-port er 5060 — samme som Asterisk:

```
sip: bind: Address already in use
```

**Løsning:** Sæt baresip til en anden port i config:

```ini
sip_listen              0.0.0.0:5090
```

Og tilføj `outbound=sip:192.168.1.2:5060` i accounts-filen så baresip
registrerer sig mod Asterisks rigtige port.

#### Problem 4: Ingen lyd efter answer — RTP timeout

Opkald blev besvaret men der var ingen lyd i nogen retning. Asterisk loggede:

```
WARNING: Attempt to send RTP to 0.0.0.0 but no destination
```

**Årsag:** `direct_media=yes` i PJSIP-endpointet. Asterisk forsøgte at sende
RTP direkte mellem endpoints, men baresip og den anden telefon var begge bag
NAT/localhost.

**Løsning:** Sæt `direct_media=no` i PJSIP-endpointet:

```ini
[1007]
type=endpoint
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
```

#### Problem 5: ctrl_tcp ikke tilgængelig

easycall.py kunne ikke forbinde til baresip:

```
[baresip] Ikke tilgaengelig (Connection refused)
```

**Årsag:** `ctrl_tcp.so` modulet var ikke loadet. Det skal eksplicit angives i config:

```ini
module                  ctrl_tcp.so
ctrl_tcp_listen         127.0.0.1:4444
```

**Vigtigt:** `ctrl_tcp_listen` linjen skal stå *efter* module-linjerne i config.
Rækkefølgen betyder noget i baresip config.

### Sådan kommunikerer easycall.py med baresip

`ctrl_tcp`-modulet bruger JSON over **netstring**-protokollen (længde:data,):

```python
import socket, json

def baresip_cmd(cmd):
    s = socket.create_connection(("127.0.0.1", 4444), timeout=1.5)
    payload = json.dumps({"command": cmd, "params": ""}).encode()
    # Netstring format: "længde:payload,"
    ns = str(len(payload)).encode() + b":" + payload + b","
    s.sendall(ns)
    resp = s.recv(4096)
    s.close()
    return resp

# Besvar opkald
baresip_cmd("accept")

# Læg på
baresip_cmd("hangup")
```

Kommandoer som easycall-daemon bruger:

| Kommando | Handling |
|----------|----------|
| `accept` | Besvar indgående opkald |
| `hangup` | Afslut aktivt opkald |
| `reginfo` | Vis registreringsstatus |

## Trin 6: HID-knapper — fra nul til fungerende

### Problemet

EasyCall-speakerphonens knapper (Answer, Hangup, Vol+/-, Mute) sidder på selve
enheden men kommunikerer trådløst via **VoIP USB Dual RF Receiver (046d:c51c)**.
Receiveren er en USB HID-enhed — men Linux genkender den som standard keyboard/mouse,
og der er ingen out-of-the-box VoIP-knap support.

Udfordringen: Find ud af hvad knapperne sender, og map dem til Asterisk-handlinger.

### Trin 6a: Identificer USB HID-enheden

```bash
lsusb | grep Logitech
# Bus 003 Device 003: ID 046d:c51c Logitech, Inc. VoIP USB Dual RF Receiver
# Bus 003 Device 004: ID 046d:0a06 Logitech, Inc. EasyCall Speakerphone

# Se hvilken driver der binder interfacet
cat /sys/bus/usb/devices/3-1.1/3-1.1:1.0/uevent
# DRIVER=usbhid  (eller usbfs hvis noget claimer den)
# INTERFACE=3/1/1  ← HID Boot Interface (keyboard)
# INTERFACE=3/1/2  ← HID Boot Interface (mouse/consumer)
```

Receiveren har to HID-interfaces:
- Interface 0 (`3/1/1`): Keyboard/Telephony — her kommer call-knapperne
- Interface 1 (`3/1/2`): Mouse/Consumer — her kommer volume-knapperne

### Trin 6b: Aflæs rå HID-data

Installer `usbhid-dump` (fra pakken `usbutils` eller separat):

```bash
sudo apt install usbhid-dump
```

Kør stream-mode og tryk på knapperne:

```bash
sudo usbhid-dump -m 046d:c51c -e stream
```

**Vigtigt:** `usbhid-dump` bruger libusb og claimer USB-interfacet eksklusivt.
Det betyder at kernel HID-driveren (usbhid) automatisk unbinder, og `/dev/hidraw*`
og `/dev/input/event*` forsvinder mens `usbhid-dump` kører.

Tryk på hver knap og noter output. Hver knap sender en 5-byte HID report:

```
003:003:001:STREAM             03 31 10 00 00   ← Answer trykket
003:003:001:STREAM             03 00 00 00 00   ← Answer sluppet
003:003:001:STREAM             03 32 10 00 00   ← Hangup trykket
003:003:001:STREAM             03 00 00 00 00   ← Hangup sluppet
003:003:001:STREAM             03 E9 00 00 00   ← Volume Up
003:003:001:STREAM             03 00 00 00 00   ← Release
003:003:001:STREAM             03 EA 00 00 00   ← Volume Down
003:003:001:STREAM             03 00 00 00 00   ← Release
003:003:001:STREAM             03 38 10 00 00   ← Mute
003:003:001:STREAM             03 00 00 00 00   ← Release
```

### Trin 6c: Forstå HID-protokollen

Report-formatet er:

```
Byte 0: Report ID (altid 0x03)
Byte 1: HID Usage ID
Byte 2: Usage Page flag (0x10 = Telephony, 0x00 = Consumer)
Byte 3-4: Altid 0x00
```

Komplet knap-mapping:

| HID Data | Usage Page | Usage ID | Knap |
|----------|-----------|----------|------|
| `03 31 10 00 00` | Telephony (0x0B) | Flash Hook (0x31) | Answer/Accept |
| `03 32 10 00 00` | Telephony (0x0B) | Drop (0x32) | Hangup/Reject |
| `03 E9 00 00 00` | Consumer (0x0C) | Volume Increment (0xE9) | Volume Up |
| `03 EA 00 00 00` | Consumer (0x0C) | Volume Decrement (0xEA) | Volume Down |
| `03 38 10 00 00` | Telephony (0x0B) | Phone Mute (0x38) | Mute |
| `03 00 00 00 00` | — | — | Release (knap sluppet) |

### Trin 6d: Driver-konflikt — usbhid vs. usbfs

Her er den største fælde. Når `usbhid-dump` kører, claimer den USB-interfacet via
libusb (usbfs-driveren). Det fungerer fint — men det betyder at:

1. Kernel HID-driveren (usbhid) **unbinder** automatisk
2. `/dev/hidraw*` devices **forsvinder**
3. `/dev/input/event*` for receiveren **forsvinder**
4. Kun `usbhid-dump`-processen kan læse HID-data

Hvis `usbhid-dump` crasher eller dræbes uden at release, sidder USB-interfacet
**låst i usbfs-driveren**, og hverken kernel-driveren eller en ny `usbhid-dump`
kan tilgå det.

**Diagnose:**

```bash
# Check hvad der binder interfacet
cat /sys/bus/usb/devices/3-1.1/3-1.1:1.0/uevent | grep DRIVER
# DRIVER=usbfs   ← PROBLEM: libusb har claimed det
# DRIVER=usbhid  ← OK: kernel HID driver

# Find den blokerende proces
sudo fuser -v /dev/bus/usb/003/003
# root  12345 F.... usbhid-dump   ← denne holder interfacet

# Se om der er en zombie usbhid-dump
ps aux | grep usbhid
```

**Fix — frigiv interfacet:**

```bash
# 1. Dræb den fastlåste proces
sudo killall -9 usbhid-dump

# 2. Tving USB re-enumerate (unbind + rebind hele enheden)
sudo bash -c 'echo 3-1.1 > /sys/bus/usb/drivers/usb/unbind'
sleep 2
sudo bash -c 'echo 3-1.1 > /sys/bus/usb/drivers/usb/bind'

# 3. Verificer at usbhid-driveren binder igen
cat /sys/bus/usb/devices/3-1.1/3-1.1:1.0/uevent | grep DRIVER
# DRIVER=usbhid
```

### Trin 6e: Python daemon — easycall_full.py

Scriptet kører `usbhid-dump` som en subprocess og parser output linje for linje.
Ved hvert knaptryk:

1. Parse hex-data fra `usbhid-dump` stdout
2. Slå op i `BUTTONS`-dict for at finde handling
3. Debounce (200ms) for at undgå dobbelt-tryk
4. Udfør handlingen (baresip-kommando, AMI hangup, amixer volume)

Samtidig kører en **AMI-klient** i en baggrundstråd der:
- Holder forbindelse til Asterisk Manager Interface (port 5038)
- Tracker aktive kanaler for vores extension
- Starter ringetone-afspilning ved indgående opkald (`Newchannel` event med `Ring`/`Ringing` state)
- Stopper ringetone når opkald besvares (`Up` state) eller afsluttes (`Hangup` event)

### Trin 6f: Installer daemon

```bash
sudo mkdir -p /opt/easycall
sudo cp easycall_full.py /opt/easycall/
sudo cp .env.example /opt/easycall/.env
# Rediger /opt/easycall/.env med dine credentials

sudo cp config/easycall.service /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable easycall
sudo systemctl start easycall

# Check log
journalctl -u easycall -f
# Eller: tail -f /var/log/easycall.log
```

### Trin 6g: Konfiguration

Rediger toppen af `easycall_full.py`:

```python
BARESIP_HOST   = "127.0.0.1"    # baresip netcat/ctrl interface
BARESIP_PORT   = 4444            # baresip ctrl port
AMI_HOST       = "127.0.0.1"    # Asterisk Manager Interface
AMI_PORT       = 5038
AMI_USER       = "admin"         # manager.conf brugernavn
AMI_SECRET     = "din-secret"    # manager.conf secret
MY_EXTENSION   = "1007"          # Den PJSIP-extension baresip bruger
```

### Trin 6h: Verificer det virker

```bash
# 1. Check at servicen kører
systemctl status easycall

# 2. Se loggen i realtid
tail -f /var/log/easycall.log

# 3. Tryk på Answer-knappen — du skal se:
# [2026-03-31 20:12:18] HID 03 31 10 00 00 → ANSWER
# [2026-03-31 20:12:18] ANSWER
# [2026-03-31 20:12:18] [baresip] /accept → ...

# 4. Ring til extension 1007 fra en anden telefon
# Du skal høre ringetonen i speakerphonen
# Tryk Answer — opkaldet besvares
# Tryk Hangup — opkaldet afsluttes
```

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
