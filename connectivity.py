"""Android validated-internet detection for AstroUltra online-first mode."""


def capabilities_have_validated_internet(has_internet, is_validated):
    """Require both Internet capability and Android's validated-network signal."""
    return bool(has_internet and is_validated)


def _android_internet_available():
    # Android's VALIDATED capability is stronger than checking whether Wi-Fi or
    # mobile data is merely connected: it indicates the OS verified Internet access.
    from jnius import autoclass
    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    manager = activity.getSystemService("connectivity")
    if manager is None:
        return False
    network = manager.getActiveNetwork()
    if network is None:
        return False
    capabilities = manager.getNetworkCapabilities(network)
    if capabilities is None:
        return False
    has_internet = bool(capabilities.hasCapability(12))  # NET_CAPABILITY_INTERNET
    is_validated = bool(capabilities.hasCapability(16))  # NET_CAPABILITY_VALIDATED
    return capabilities_have_validated_internet(has_internet, is_validated)


def _desktop_internet_available(timeout=3):
    from urllib.request import Request, urlopen
    request = Request(
        "https://connectivitycheck.gstatic.com/generate_204",
        headers={"User-Agent": "AstroUltra-connectivity-check"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status == 204
    except Exception:
        return False


def is_internet_available():
    """Return True only when a usable Internet route is verified; fail closed."""
    try:
        from kivy.utils import platform
    except Exception:
        platform = ""
    try:
        if platform == "android":
            return _android_internet_available()
        return _desktop_internet_available()
    except Exception:
        return False
