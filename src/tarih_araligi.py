from __future__ import annotations
import datetime


class TarihAraligi:


    def __init__(self, baslangic: str | datetime.datetime, bitis: str | datetime.datetime):

        self.baslangic = self._parse(baslangic)
        self.bitis = self._parse(bitis)

    @staticmethod
    def _parse(d: str | datetime.datetime) -> datetime.datetime:
        if isinstance(d, datetime.datetime):
            return d
        return datetime.datetime.strptime(d, "%Y-%m-%d")

    @property
    def start_ms(self) -> int:

        return int(self.baslangic.timestamp() * 1000)

    @property
    def end_ms(self) -> int:

        return int(self.bitis.replace(hour=23, minute=59, second=59).timestamp() * 1000)

    @property
    def start_str(self) -> str:
        return self.baslangic.strftime("%Y-%m-%d")

    @property
    def end_str(self) -> str:
        return self.bitis.strftime("%Y-%m-%d")

    def __repr__(self):
        return f"TarihAraligi({self.start_str} → {self.end_str} | {self.start_ms}–{self.end_ms})"


    @classmethod
    def bu_ay(cls) -> "TarihAraligi":
        bugun = datetime.date.today()
        ilk = bugun.replace(day=1)
        return cls(ilk.isoformat(), bugun.isoformat())

    @classmethod
    def gecen_ay(cls) -> "TarihAraligi":
        bugun = datetime.date.today()
        gecen = bugun.replace(day=1) - datetime.timedelta(days=1)
        ilk = gecen.replace(day=1)
        return cls(ilk.isoformat(), gecen.isoformat())

    @classmethod
    def son_30_gun(cls) -> "TarihAraligi":
        bugun = datetime.date.today()
        otuz_once = bugun - datetime.timedelta(days=30)
        return cls(otuz_once.isoformat(), bugun.isoformat())

    @classmethod
    def son_7_gun(cls) -> "TarihAraligi":
        bugun = datetime.date.today()
        yedi_once = bugun - datetime.timedelta(days=7)
        return cls(yedi_once.isoformat(), bugun.isoformat())

    @classmethod
    def yil_basindan(cls) -> "TarihAraligi":
        bugun = datetime.date.today()
        ilk = bugun.replace(month=1, day=1)
        return cls(ilk.isoformat(), bugun.isoformat())
