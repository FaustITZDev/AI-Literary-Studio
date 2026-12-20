import ctypes
import os
from ctypes import wintypes
from . import storage as st

_SESSION={}
def _dpapi(value,entropy,protect):
    if os.name!="nt":raise RuntimeError("Protected key storage requires Windows DPAPI. Choose session-only on this system.")
    class Blob(ctypes.Structure):
        _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
    def blob(data):
        array=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
        return Blob(len(data),array),array
    incoming,in_array=blob(value); context,c_array=blob(entropy);out=Blob()
    cp=ctypes.WinDLL("crypt32",use_last_error=True);free=ctypes.WinDLL("kernel32",use_last_error=True).LocalFree
    free.argtypes,free.restype=[ctypes.c_void_p],ctypes.c_void_p
    fn=cp.CryptProtectData if protect else cp.CryptUnprotectData;ptr=ctypes.POINTER(Blob)
    fn.argtypes=[ptr,wintypes.LPCWSTR if protect else ctypes.c_void_p,ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ptr];fn.restype=wintypes.BOOL
    try:
        if not fn(ctypes.byref(incoming),"AI Literary Studio" if protect else None,ctypes.byref(context),None,None,1,ctypes.byref(out)):
            raise RuntimeError("Windows could not unlock the provider credential for this account.")
        return ctypes.string_at(out.pbData,out.cbData)
    finally:
        if out.pbData:
            ctypes.memset(out.pbData,0,out.cbData);free(out.pbData)
        ctypes.memset(in_array,0,len(value));ctypes.memset(c_array,0,len(entropy))
def identity(p):return st.digest([p["id"],p["kind"],p["base_url"]])
def path(p):return st.safe_child(st.home(),"credentials",identity(p)+".dpapi")
def has(p):return (str(st.home()),identity(p)) in _SESSION or path(p).exists()
def get(p):
    k=(str(st.home()),identity(p))
    if k in _SESSION:return _SESSION[k]
    f=path(p)
    if not f.exists():return ""
    if f.stat().st_size>32_000:raise ValueError("Invalid credential file.")
    return _dpapi(f.read_bytes(),identity(p).encode("ascii"),False).decode("utf-8")
def remove(p):
    _SESSION.pop((str(st.home()),identity(p)),None);path(p).unlink(missing_ok=True)
def validate(value):
    key=st.string(value,4096,True)
    if not key.isascii() or any(ord(c)<33 or ord(c)>126 for c in key):raise ValueError("Invalid credential characters.")
    return key

def put(p,value,session_only=False):
    key=validate(value)
    if session_only:
        _SESSION[(str(st.home()),identity(p))]=key;path(p).unlink(missing_ok=True)
    else:
        protected=_dpapi(key.encode(),identity(p).encode("ascii"),True)
        st.atomic(path(p),protected);_SESSION.pop((str(st.home()),identity(p)),None)

