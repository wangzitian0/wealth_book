"""ISO 4217 currencies, and the decimal places each one is shown with."""

from dataclasses import dataclass

from wealth_book.money.errors import InvalidCurrencyError

ISO_4217_CODES: frozenset[str] = frozenset(
    """
    AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN BZD
    CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD
    GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT
    LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR
    NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP
    STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VED VES VND VUV WST XAF XAG
    XAU XCD XOF XPF YER ZAR ZMW ZWL
    """.split()
)

# Every code not listed here has 2 places. Gold and silver have none in ISO 4217: they keep the 4 stored places.
DISPLAY_PLACES: dict[str, int] = {
    **dict.fromkeys("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split(), 0),
    **dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3),
    **dict.fromkeys(("XAG", "XAU"), 4),
}


def normalize_currency_code(text: str) -> str:
    """Strip and upper case. It does not check that the code exists."""
    return text.strip().upper()


@dataclass(frozen=True)
class Currency:
    """A checked ISO 4217 code."""

    code: str

    def __post_init__(self) -> None:
        code = normalize_currency_code(self.code) if isinstance(self.code, str) else None
        if code not in ISO_4217_CODES:
            raise InvalidCurrencyError(f"not an ISO 4217 currency code: {self.code!r}")
        object.__setattr__(self, "code", code)


def as_currency(value: Currency | str) -> Currency:
    return value if isinstance(value, Currency) else Currency(value)
