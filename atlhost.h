#pragma once
#include "atlbase.h"

// AtlAxWin dynamic loader
typedef BOOL (WINAPI *FnAtlAxWinInit)(void);
typedef HRESULT (WINAPI *FnAtlAxGetControl)(HWND, IUnknown**);

inline BOOL AtlAxWinInit(void) {
    HMODULE hAtl = LoadLibrary(TEXT("atl.dll"));
    if (!hAtl) hAtl = LoadLibrary(TEXT("atl100.dll"));
    if (!hAtl) hAtl = LoadLibrary(TEXT("atl140.dll"));
    if (hAtl) {
        FnAtlAxWinInit pfn = (FnAtlAxWinInit)GetProcAddress(hAtl, "AtlAxWinInit");
        if (pfn) return pfn();
    }
    return FALSE;
}

inline HRESULT AtlAxGetControl(HWND hWnd, IUnknown** pp) {
    HMODULE hAtl = GetModuleHandle(TEXT("atl.dll"));
    if (!hAtl) hAtl = GetModuleHandle(TEXT("atl100.dll"));
    if (!hAtl) hAtl = GetModuleHandle(TEXT("atl140.dll"));
    if (hAtl) {
        FnAtlAxGetControl pfn = (FnAtlAxGetControl)GetProcAddress(hAtl, "AtlAxGetControl");
        if (pfn) return pfn(hWnd, pp);
    }
    return E_FAIL;
}
