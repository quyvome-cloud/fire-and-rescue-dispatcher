// Fire and Rescue Dispatcher: máy chủ cục bộ (chỉ 127.0.0.1) + bản đồ nhúng sẵn trong exe.
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

__asm__(".section .rdata,\"dr\"\n"
        ".globl gz_start\n.globl gz_end\n"
        "gz_start:\n.incbin \"map.html.gz\"\ngz_end:\n.text\n");
extern const char gz_start[], gz_end[];

#define STR2(x) #x
#define STR(x) STR2(x)
#define BUILD_ID "FRD-" STR(MAP_HASH)   // chỉ mở lại đúng bản đang chạy

static volatile LONG viewers = 0;
static volatile ULONGLONG last_seen = 0;
static int port = 8765;

static void send_all(SOCKET s, const char *p, long n) {
    while (n > 0) {
        int k = send(s, p, n > 65536 ? 65536 : (int)n, 0);
        if (k <= 0) return;
        p += k; n -= k;
    }
}

static void reply(SOCKET s, const char *status, const char *type,
                  const char *extra, const char *body, long n) {
    char h[512];
    snprintf(h, sizeof h,
             "HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %ld\r\n%s"
             "Cache-Control: no-store\r\nConnection: close\r\n\r\n",
             status, type, n, extra);
    send_all(s, h, (long)strlen(h));
    send_all(s, body, n);
}

/* ---- duty_schedule.json cạnh file exe: GET /schedule.json ---- */
static char *read_sidecar(long *out_n) {
    char path[MAX_PATH * 2];
    DWORD n = GetModuleFileNameA(NULL, path, (DWORD)sizeof path);
    if (n == 0 || n >= sizeof path) {
        if (!GetCurrentDirectoryA((DWORD)sizeof path - 20, path)) return NULL;
        strncat(path, "\\", sizeof path - strlen(path) - 1);
    } else {
        char *slash = strrchr(path, '\\');
        if (slash) slash[1] = 0; else path[0] = 0;
    }
    strncat(path, "duty_schedule.json", sizeof path - strlen(path) - 1);
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size < 0 || size > 32L * 1024 * 1024) { fclose(f); return NULL; }
    char *buf = (char *)malloc((size_t)size + 1);
    if (!buf) { fclose(f); return NULL; }
    size_t got = fread(buf, 1, (size_t)size, f);
    fclose(f);
    buf[got] = 0;
    *out_n = (long)got;
    return buf;
}

static DWORD WINAPI handle(LPVOID arg) {
    SOCKET s = (SOCKET)arg;
    char req[8192];
    int len = 0, k;
    req[0] = 0;
    while (len < (int)sizeof req - 1 && !strstr(req, "\r\n\r\n")) {
        k = recv(s, req + len, sizeof req - 1 - len, 0);
        if (k <= 0) goto done;
        len += k; req[len] = 0;
    }
    char host[64];
    snprintf(host, sizeof host, "Host: 127.0.0.1:%d\r\n", port);
    if (!strstr(req, host)) {
        reply(s, "403 Forbidden", "text/plain", "", "", 0);
    } else if (!strncmp(req, "GET /ping ", 10)) {
        reply(s, "200 OK", "text/plain", "", BUILD_ID, (long)strlen(BUILD_ID));
    } else if (!strncmp(req, "GET /alive ", 11)) {
        const char *h = "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                        "Cache-Control: no-store\r\n\r\nretry: 1000\n\n";
        InterlockedIncrement(&viewers);
        send_all(s, h, (long)strlen(h));
        while (recv(s, req, sizeof req, 0) > 0) {}   // chờ đến khi đóng trang
        last_seen = GetTickCount64();
        InterlockedDecrement(&viewers);
    } else if (!strncmp(req, "GET /schedule.json", 18) &&
               (req[18] == ' ' || req[18] == '?')) {
        long n = 0;
        char *body = read_sidecar(&n);
        if (body) {
            reply(s, "200 OK", "application/json; charset=utf-8", "", body, n);
            free(body);
        } else {
            reply(s, "404 Not Found", "text/plain", "", "", 0);
        }
    } else if (!strncmp(req, "GET / ", 6)) {
        reply(s, "200 OK", "text/html; charset=utf-8", "Content-Encoding: gzip\r\n",
              gz_start, (long)(gz_end - gz_start));
    } else {
        reply(s, "404 Not Found", "text/plain", "", "", 0);
    }
done:
    shutdown(s, SD_SEND);
    closesocket(s);
    return 0;
}

static void open_map(void) {
    char url[64], args[96];
    if (getenv("PC07_NO_BROWSER")) return;
    snprintf(url, sizeof url, "http://127.0.0.1:%d/", port);
    snprintf(args, sizeof args, "--app=%s --start-maximized", url);
    // Ưu tiên Edge dạng cửa sổ ứng dụng; không có thì dùng trình duyệt mặc định
    if ((INT_PTR)ShellExecuteA(NULL, "open", "msedge.exe", args, NULL, SW_SHOWMAXIMIZED) <= 32)
        ShellExecuteA(NULL, "open", url, NULL, NULL, SW_SHOWNORMAL);
}

static int is_ours(int p) {
    SOCKET s = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = inet_addr("127.0.0.1");
    a.sin_port = htons(p);
    DWORD t = 1500;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (char *)&t, sizeof t);
    int ok = 0;
    if (connect(s, (struct sockaddr *)&a, sizeof a) == 0) {
        char q[96], r[512];
        int len = 0, k;
        snprintf(q, sizeof q, "GET /ping HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n", p);
        send_all(s, q, (long)strlen(q));
        while (len < (int)sizeof r - 1 && (k = recv(s, r + len, sizeof r - 1 - len, 0)) > 0)
            len += k;
        r[len] = 0;
        ok = strstr(r, "\r\n\r\n" BUILD_ID) != NULL;
    }
    closesocket(s);
    return ok;
}

int WINAPI WinMain(HINSTANCE i, HINSTANCE p, LPSTR c, int show) {
    WSADATA w;
    if (WSAStartup(MAKEWORD(2, 2), &w)) return 1;
    SOCKET srv = INVALID_SOCKET;
    for (port = 8765; port < 8775; port++) {
        SOCKET s = socket(AF_INET, SOCK_STREAM, 0);
        BOOL yes = TRUE;
        setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (char *)&yes, sizeof yes);
        struct sockaddr_in a = {0};
        a.sin_family = AF_INET;
        a.sin_addr.s_addr = inet_addr("127.0.0.1");
        a.sin_port = htons(port);
        if (!bind(s, (struct sockaddr *)&a, sizeof a) && !listen(s, 16)) { srv = s; break; }
        closesocket(s);
        if (is_ours(port)) { open_map(); return 0; }   // đã chạy rồi: mở lại cửa sổ
    }
    if (srv == INVALID_SOCKET) {
        MessageBoxW(NULL, L"Không mở được cổng 8765-8774.", L"Fire and Rescue Dispatcher", MB_ICONERROR);
        return 1;
    }
    last_seen = GetTickCount64();
    open_map();
    int opened = 0;
    for (;;) {
        fd_set r;
        FD_ZERO(&r);
        FD_SET(srv, &r);
        struct timeval tv = {1, 0};
        if (select(0, &r, NULL, NULL, &tv) > 0) {
            SOCKET s = accept(srv, NULL, NULL);
            if (s != INVALID_SOCKET) {
                HANDLE t = CreateThread(NULL, 0, handle, (LPVOID)s, 0, NULL);
                if (t) CloseHandle(t); else closesocket(s);
            }
        }
        // Tự thoát sau khi đóng hết trang (hoặc 3 phút không trang nào kết nối)
        if (viewers > 0) opened = 1;
        else if (GetTickCount64() - last_seen > (opened ? 10000u : 180000u)) break;
    }
    closesocket(srv);
    WSACleanup();
    return 0;
}
