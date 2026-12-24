#pragma once
#include <windows.h>
#include <ole2.h>
#include <oaidl.h>
#include <mshtml.h>
#include <exdisp.h>

#define _ATL
#define _ATL_VER 0x0E00

#define BEGIN_OBJECT_MAP(x) static _ATL_OBJMAP_ENTRY x[] = {
#define END_OBJECT_MAP() {0} };

struct _ATL_OBJMAP_ENTRY { int dummy; };

class CComModule {
public:
    void Init(_ATL_OBJMAP_ENTRY*, HINSTANCE, const GUID*) {}
    void Term() {}
};

template <class T>
class CComPtr {
public:
    T* p;
    CComPtr() : p(NULL) {}
    CComPtr(T* lp) : p(lp) { if (p) p->AddRef(); }
    CComPtr(const CComPtr<T>& lp) : p(lp.p) { if (p) p->AddRef(); }
    ~CComPtr() { if (p) p->Release(); }
    void Release() { if (p) { T* pt = p; p = NULL; pt->Release(); } }
    operator T*() const { return p; }
    T& operator*() const { return *p; }
    T** operator&() { return &p; }
    T* operator->() const { return p; }
    bool operator!() const { return (p == NULL); }
    T* operator=(T* lp) {
        if (lp) lp->AddRef();
        if (p) p->Release();
        p = lp;
        return lp;
    }
    T* operator=(const CComPtr<T>& lp) {
        return operator=(lp.p);
    }
    template <class Q>
    HRESULT QueryInterface(Q** pp) const {
        if (!p) return E_POINTER;
        return p->QueryInterface(__uuidof(Q), (void**)pp);
    }
};

template <class T, const IID* piid = &__uuidof(T)>
class CComQIPtr : public CComPtr<T> {
public:
    CComQIPtr() {}
    CComQIPtr(T* lp) : CComPtr<T>(lp) {}
    CComQIPtr(IUnknown* lp) {
        if (lp) lp->QueryInterface(*piid, (void**)&this->p);
    }
    T* operator=(IUnknown* lp) {
        this->Release();
        if (lp) lp->QueryInterface(*piid, (void**)&this->p);
        return this->p;
    }
    T* operator=(const CComQIPtr<T, piid>& lp) {
        return operator=(lp.p);
    }
};

class CComVariant : public tagVARIANT {
public:
    CComVariant() { VariantInit(this); }
    CComVariant(LPCTSTR lpsz) {
        VariantInit(this);
        vt = VT_BSTR;
        bstrVal = SysAllocString(lpsz);
    }
    ~CComVariant() { VariantClear(this); }
};
