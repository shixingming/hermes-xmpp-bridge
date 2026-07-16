# Openfire XMPP Server Management

Comprehensive reference for managing an Openfire XMPP server — version upgrades, SSL certificate lifecycle, server domain discovery, and configuration paths.

## Version Upgrade (e.g., 4.9.x → 5.x)

### Prerequisites
- Openfire deb package installed via `dpkg`
- Root or sudo access
- Backup space (~100MB for configs + database)
- OpenJDK 11+ (`java -version`)

### Step-by-Step

```bash
# 1. Check current version
dpkg -l openfire | tail -1

# 2. Verify GitHub latest release
curl -sL "https://api.github.com/repos/igniterealtime/Openfire/releases/latest" | \
  python3 -c "import sys,json; d=json.load(sys.stdin); print(d['tag_name'], d['published_at'])"

# 3. Handle GFW Issues (China)
# Option A: Download locally via proxy, SCP to server
curl -x http://proxy:port -L -o openfire.deb \
  "https://github.com/igniterealtime/Openfire/releases/download/v5.0.4/openfire_5.0.4_all.deb"
sshpass -p 'password' scp openfire.deb user@server:~/openfire.deb

# Option B: Direct download with proxy on the server
export http_proxy=http://proxy:port
export https_proxy=http://proxy:port
wget "https://github.com/igniterealtime/Openfire/releases/download/v5.0.4/openfire_5.0.4_all.deb"

# 4. Backup configuration
BACKUP_DIR="/root/openfire-backup-$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"
sudo cp -r /etc/openfire "$BACKUP_DIR/etc-openfire"
sudo cp -r /var/lib/openfire/conf "$BACKUP_DIR/var-lib-openfire-conf"

# 5. Stop service
sudo systemctl stop openfire

# 6. Install the .deb
sudo dpkg -i ~/openfire_5.0.4_all.deb
# Accept new config files when prompted
# Note: Openfire 5 uses native systemd; 4.x used init.d — deb handles migration

# 7. Fix deps if needed
sudo apt-get install -f

# 8. Start and verify
sudo systemctl daemon-reload
sudo systemctl start openfire
sleep 5

# Verify
systemctl status openfire             # Should show active (running)
dpkg -l openfire | tail -1            # Should show 5.0.4
ss -tlnp | grep -E '9090|5222|7443'  # All 3 ports listening
```

### Upgrade Verification Table

| Check | Command | Expected |
|-------|---------|----------|
| Version | `dpkg -l openfire` | 5.0.4 |
| Service | `systemctl status openfire` | active (running) |
| Admin port | `nc -zv localhost 9090` | open |
| XMPP port | `nc -zv localhost 5222` | open |
| HTTPS port | `nc -zv localhost 7443` | open |
| XMPP stream | See "Server Domain Discovery" below | `from="domain"` |

### Remote Upgrade via SSH (no TTY)

When the target server has no SSH TTY access:

```bash
# Use sshpass with sudo -S for non-interactive sudo
sshpass -p 'password' ssh user@server "echo 'sudo_pass' | sudo -S dpkg -i ~/openfire_5.0.4_all.deb"
sshpass -p 'password' ssh user@server \
  "echo 'sudo_pass' | sudo -S systemctl start openfire && sleep 5 && \
   dpkg -l openfire | tail -1 && ss -tlnp | grep -E '9090|5222|7443'"
```

### Downgrade

```bash
sudo systemctl stop openfire
sudo dpkg -i /path/to/openfire_4.9.2_all.deb  # if you have the old .deb
sudo cp -r "$BACKUP_DIR/etc-openfire" /etc/openfire
sudo cp -r "$BACKUP_DIR/var-lib-openfire-conf" /var/lib/openfire/conf
sudo systemctl start openfire
```

### Pitfalls

- **sudo TTY requirement**: Openfire config files are root-owned. Use `echo 'password' | sudo -S command` or `ssh -t` for TTY allocation.
- **Java version**: Openfire 5.x requires Java 11+. Verify with `java -version`.
- **Data preservation**: `dpkg -i` upgrade preserves database and user data in `/var/lib/openfire/`. Only `/etc/openfire/` config needs backup.
- **Bot reconnection**: If an XMPP relay bot was running when Openfire was stopped, the bot will disconnect. Ensure the bot script has a proper reconnection loop.
- **dpkg fails with dependency errors**: `sudo apt-get install -f` to fix.
- **GitHub download timeout (0-byte file)**: Use a proxy or download locally.

## SSL Certificate Configuration

### Defaults
- **Keystore location:** `/var/lib/openfire/conf/openfire.keystore`
- **Format:** JKS (Java KeyStore) — NOT PEM
- **Default password:** `changeit`
- **Config file:** `/etc/openfire/openfire.xml` (root-owned, 600 permissions)
- **Openfire ships with a default self-signed cert**

### Generate Self-Signed Certificate (RSA 4096)

```bash
# 1. Generate key pair
openssl req -x509 -newkey rsa:4096 -keyout openfire-key.pem \
  -out openfire-cert.pem -days 3650 -passout pass:yourpassword \
  -subj "/CN=your.server.domain.or.ip"

# 2. Convert to PKCS12
openssl pkcs12 -export -in openfire-cert.pem -inkey openfire-key.pem \
  -out openfire-keystore.p12 -passin pass:yourpassword \
  -passout pass:yourpassword

# 3. Convert to JKS (Openfire/Java format)
keytool -importkeystore -srckeystore openfire-keystore.p12 \
  -srcstoretype pkcs12 -destkeystore openfire.keystore \
  -deststoretype jks -srcstorepass yourpassword \
  -deststorepass yourpassword

# 4. Deploy
sudo cp openfire.keystore /var/lib/openfire/conf/
sudo chown openfire:openfire /var/lib/openfire/conf/openfire.keystore
sudo systemctl restart openfire
```

### Verify Deployed Certificate

```bash
# Via HTTPS (port 7443)
echo | openssl s_client -connect HOST:7443 2>/dev/null | openssl x509 -noout -subject -issuer -dates

# Via XMPP STARTTLS (port 5222)
echo | openssl s_client -starttls xmpp -connect HOST:5222 2>/dev/null | openssl x509 -noout -subject
```

### Certificate Notes
- The CN in the certificate must match the server name/IP clients will use
- XMPP clients connecting with STARTTLS (port 5222) will see this certificate
- Self-signed certs require `ssl_ctx.verify_mode = ssl.CERT_NONE` in slixmpp bots

## XMPP Server Domain Discovery

Use a raw socket to discover the server's announced domain before writing a full bot:

```python
import socket, time
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.settimeout(10)
sock.connect(('server_ip', 5222))
stream_open = '<?xml version="1.0"?><stream:stream to="server_ip" version="1.0" xmlns="jabber:client" xmlns:stream="http://etherx.jabber.org/streams">'
sock.send(stream_open.encode())
time.sleep(2)
data = sock.recv(4096)
print(data.decode('utf-8', errors='replace'))
sock.close()
```

Look for `from="<domain>"` — this is the server's XMPP domain name. Also check `<mechanism>PLAIN</mechanism>` to verify password auth is supported.

One-liner:
```bash
python3 -c "
import socket, time
s=socket.socket(); s.settimeout(10)
s.connect(('HOST', 5222))
s.send(b'<?xml version=\"1.0\"?><stream:stream to=\"HOST\" version=\"1.0\" xmlns=\"jabber:client\" xmlns:stream=\"http://etherx.jabber.org/streams\">')
time.sleep(2); print(s.recv(4096).decode()); s.close()
"
```

## Debian/Ubuntu Paths

| Component | Path |
|-----------|------|
| Config | `/etc/openfire/openfire.xml` |
| Keystore | `/var/lib/openfire/conf/openfire.keystore` |
| Plugins | `/usr/share/openfire/plugins/` |
| Logs | `/var/log/openfire/` |
| Service | `systemctl status openfire` |
| Service unit | `/lib/systemd/system/openfire.service` |

## Port Reference

| Port | Service | Purpose |
|------|---------|---------|
| 5222 | XMPP Client (STARTTLS) | Client connections |
| 5223 | XMPP Client (Direct TLS) | Legacy direct TLS |
| 9090 | HTTP | Admin console (web UI) |
| 9091 | HTTPS | Admin console (TLS, alt) |
| 7443 | HTTPS | Encrypted admin |
