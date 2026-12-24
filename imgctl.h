#pragma once
#include <windows.h>

#ifndef _HDIB_DEFINED
#define _HDIB_DEFINED
DECLARE_HANDLE(HDIB);
#endif

typedef HDIB (WINAPI *TODIB)(LPCSTR);
typedef BOOL (WINAPI *DELETEDIB)(HDIB);
typedef BOOL (WINAPI *HEADDIB)(HDIB, LPBITMAPINFOHEADER);
typedef HDIB (WINAPI *COPYDIB)(HDIB);
typedef HDIB (WINAPI *TURNDIBEX)(HDIB, int, COLORREF);
typedef BOOL (WINAPI *GRAYDIB)(HDIB, int);
typedef BOOL (WINAPI *GAMMADIB)(HDIB, int, int, int);
typedef BOOL (WINAPI *CONTRASTDIB)(HDIB, int, int, int);
typedef BOOL (WINAPI *DIBTODCEX)(HDC, int, int, int, int, HDIB, int, int, int, int, DWORD);
typedef HDIB (WINAPI *DCTODIB)(HDC, int, int, int, int);
typedef BOOL (WINAPI *DIBTOBMP)(LPCSTR, HDIB);
typedef BOOL (WINAPI *DIBTOPNG)(LPCSTR, HDIB, BOOL);
