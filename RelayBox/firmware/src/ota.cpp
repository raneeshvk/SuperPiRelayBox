#include "ota.h"
#include <Ethernet_Generic.hpp> // the .h (with implementation) is included only in main.cpp
#include <Updater.h>

#define HTTP_TIMEOUT_MS 15000
#define MANIFEST_MAX 512

// Manifest served by the central server, plain text key=value lines:
//   version=1.2.0
//   file=firmware-1.2.0.bin       (relative to the manifest, /absolute, or http://...)
//   md5=0123456789abcdef0123456789abcdef   (optional, recommended)
struct Manifest
{
  char version[24];
  char file[160];
  char md5[33];
};

static int compareVersions(const char *a, const char *b)
{
  for (int i = 0; i < 3; i++)
  {
    long va = strtol(a, (char **)&a, 10);
    long vb = strtol(b, (char **)&b, 10);
    if (va != vb)
      return va < vb ? -1 : 1;
    if (*a == '.')
      a++;
    if (*b == '.')
      b++;
  }
  return 0;
}

// Sends a GET and consumes the response headers. Returns the HTTP status
// code (or -1 on connection failure); contentLength is -1 if not given.
static int httpGet(EthernetClient &client, const char *host, uint16_t port,
                   const char *path, long &contentLength, Print &log)
{
  contentLength = -1;
  client.setConnectionTimeout(HTTP_TIMEOUT_MS);
  client.setTimeout(HTTP_TIMEOUT_MS);
  if (!client.connect(host, port))
  {
    log.print("OTA: cannot connect to ");
    log.print(host);
    log.print(":");
    log.println(port);
    return -1;
  }

  // HTTP/1.0 so the server never answers with chunked encoding
  client.print("GET ");
  client.print(path);
  client.print(" HTTP/1.0\r\nHost: ");
  client.print(host);
  client.print("\r\nUser-Agent: RelayBox/" FW_VERSION "\r\nConnection: close\r\n\r\n");

  char line[128];
  size_t n = client.readBytesUntil('\n', line, sizeof(line) - 1);
  line[n] = '\0';
  int status = -1;
  const char *sp = strchr(line, ' ');
  if (strncmp(line, "HTTP/", 5) == 0 && sp)
  {
    status = atoi(sp + 1);
  }

  while (client.connected() || client.available())
  {
    n = client.readBytesUntil('\n', line, sizeof(line) - 1);
    line[n] = '\0';
    if (n > 0 && line[n - 1] == '\r')
      line[--n] = '\0';
    if (n == 0)
      break; // end of headers
    if (strncasecmp(line, "Content-Length:", 15) == 0)
    {
      contentLength = atol(line + 15);
    }
  }
  return status;
}

static bool fetchManifest(const NetConfig &net, const uint8_t *mac, Manifest &m, Print &log)
{
  char path[OTA_PATH_LEN + 48];
  snprintf(path, sizeof(path), "%s%cmac=%02X%02X%02X%02X%02X%02X&ver=%s",
           net.otaPath, strchr(net.otaPath, '?') ? '&' : '?',
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5], FW_VERSION);

  EthernetClient client;
  long len;
  int status = httpGet(client, net.otaHost, net.otaPort, path, len, log);
  if (status != 200)
  {
    if (status > 0)
    {
      log.print("OTA: manifest HTTP status ");
      log.println(status);
    }
    client.stop();
    return false;
  }

  char body[MANIFEST_MAX + 1];
  size_t got = client.readBytes(body, MANIFEST_MAX);
  body[got] = '\0';
  client.stop();

  memset(&m, 0, sizeof(m));
  char *save;
  for (char *ln = strtok_r(body, "\n", &save); ln; ln = strtok_r(nullptr, "\n", &save))
  {
    size_t l = strlen(ln);
    while (l > 0 && (ln[l - 1] == '\r' || ln[l - 1] == ' '))
      ln[--l] = '\0';
    char *eq = strchr(ln, '=');
    if (!eq)
      continue;
    *eq = '\0';
    const char *key = ln;
    const char *val = eq + 1;
    if (strcasecmp(key, "version") == 0)
      strlcpy(m.version, val, sizeof(m.version));
    else if (strcasecmp(key, "file") == 0)
      strlcpy(m.file, val, sizeof(m.file));
    else if (strcasecmp(key, "md5") == 0)
      strlcpy(m.md5, val, sizeof(m.md5));
  }

  if (m.version[0] == '\0' || m.file[0] == '\0')
  {
    log.println("OTA: manifest missing 'version' or 'file'");
    return false;
  }
  return true;
}

// Resolve the manifest's file= entry into host/port/path
static bool resolveImage(const NetConfig &net, const char *file, NetConfig &img)
{
  img = net;
  if (strncasecmp(file, "http://", 7) == 0)
  {
    return parseOtaUrl(file, img);
  }
  if (file[0] == '/')
  {
    if (strlen(file) >= OTA_PATH_LEN)
      return false;
    strcpy(img.otaPath, file);
    return true;
  }
  // relative to the manifest's directory
  const char *slash = strrchr(net.otaPath, '/');
  size_t dirLen = slash ? (size_t)(slash - net.otaPath + 1) : 0;
  if (dirLen + strlen(file) >= OTA_PATH_LEN)
    return false;
  memcpy(img.otaPath, net.otaPath, dirLen);
  strcpy(img.otaPath + dirLen, file);
  return true;
}

static bool downloadImage(const NetConfig &img, const char *md5, Print &log)
{
  log.print("OTA: downloading ");
  printOtaUrl(log, img);
  log.println();

  EthernetClient client;
  long len;
  int status = httpGet(client, img.otaHost, img.otaPort, img.otaPath, len, log);
  if (status != 200 || len <= 0)
  {
    log.print("OTA: image HTTP status ");
    log.print(status);
    log.print(", length ");
    log.println(len);
    client.stop();
    return false;
  }

  if (!Update.begin(len))
  {
    log.print("OTA: cannot start update: ");
    Update.printError(log);
    client.stop();
    return false;
  }
  if (md5[0] && !Update.setMD5(md5))
  {
    log.println("OTA: bad md5 in manifest");
    Update.end();
    client.stop();
    return false;
  }

  uint8_t buf[1024];
  long written = 0;
  int lastPct = -1;
  unsigned long lastData = millis();
  while (written < len)
  {
    int avail = client.available();
    if (avail > 0)
    {
      int n = client.read(buf, min((long)sizeof(buf), min((long)avail, len - written)));
      if (n > 0)
      {
        if (Update.write(buf, n) != (size_t)n)
        {
          log.print("OTA: write failed: ");
          Update.printError(log);
          break;
        }
        written += n;
        lastData = millis();
        int pct = written * 100 / len;
        if (pct / 10 != lastPct / 10)
        {
          lastPct = pct;
          log.print("OTA: ");
          log.print(pct);
          log.println("%");
        }
      }
    }
    else if (!client.connected() || millis() - lastData > HTTP_TIMEOUT_MS)
    {
      log.println("OTA: connection lost");
      break;
    }
  }
  client.stop();

  if (written != len)
  {
    Update.end(); // discards the partial image
    return false;
  }
  if (!Update.end())
  {
    log.print("OTA: verify failed: ");
    Update.printError(log);
    return false;
  }
  return true;
}

OtaResult otaCheckAndUpdate(const NetConfig &net, const uint8_t *mac, bool force, Print &log)
{
  if (net.otaHost[0] == '\0')
  {
    log.println("OTA: no server configured (SET OTAURL ...)");
    return OTA_FAILED;
  }

  Manifest m;
  if (!fetchManifest(net, mac, m, log))
  {
    return OTA_FAILED;
  }

  log.print("OTA: running " FW_VERSION ", server has ");
  log.println(m.version);
  if (!force && compareVersions(m.version, FW_VERSION) <= 0)
  {
    log.println("OTA: up to date");
    return OTA_NO_UPDATE;
  }

  NetConfig img;
  if (!resolveImage(net, m.file, img))
  {
    log.println("OTA: invalid 'file' in manifest");
    return OTA_FAILED;
  }
  if (!downloadImage(img, m.md5, log))
  {
    return OTA_FAILED;
  }
  log.println("OTA: image staged, it is applied on reboot");
  return OTA_STAGED;
}
