r"""Bench'i Python'dan kurmak: istasyon dosyasını yükle, denetle, hazırla, aç, kullan, kapat.

    python build_bench.py                 sim (donanım yok)
    python build_bench.py full            laboratuvar: önce kontrol, eksikse hazırlar (--apply)
    python build_bench.py full --apply

# ---------------------------------------------------------------------------------------------------------
# Aynı işler terminalden (bu dosyadaki her adımın komut karşılığı):
#
#   1. Kurulum (bir kez):
#        pip install -e <asl_testing reposu>          asl station komutu ve asl_testing paketi
#        pip install pyserial                         seri hatlar (Moxa) ve seri güç kaynağı için
#
#   2. Bu bilgisayara özel değerler (COM no, IP):
#        copy stations\local.toml.example stations\local.toml      (Linux: cp ...) ve düzenleyin
#
#   3. İstasyonu kontrol et / hazırla:
#        asl station status full          her parça OK / DIFF (HttpCom, INI, config, COM, UDP, güç kaynağı)
#        asl station check  full          yalnızca farklar, hiçbir şey değiştirmez
#        asl station apply  full          HttpCom'u başlat, INI'yi yaz, config gönder, güç değerlerini yaz
#        (asl station yoksa: python -m asl_testing.station apply full)
#
#   4. Testleri koş:
#        pytest --station=full                              pytest
#        set ASL_STATION=full  &  python -m unittest discover -s tests       (Windows cmd)
#        $env:ASL_STATION="full"; python -m unittest discover -s tests       (PowerShell)
#        ASL_STATION=full python -m unittest discover -s tests              (Linux)
#        (hazırlık kontrolünü atlamak: istasyon dosyasında station_check = false)
#
#   5. Toml'suz (elle) bench:
#        pytest --station=hand-lab
# ---------------------------------------------------------------------------------------------------------
"""

import argparse
import sys

from asl_testing import Bench
from asl_testing.bench.dut import State
from asl_testing.station import Station, StationError, apply, check
from dev.messages import data_report, data_request


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Bench'i Python'dan kurma örneği")
    parser.add_argument("station", nargs="?", default="sim", help="stations/<ad>.toml (varsayılan: sim)")
    parser.add_argument("--apply", action="store_true", help="istasyon hazır değilse hazırla (asl station apply)")
    args = parser.parse_args(argv)

    # 1. İstasyon dosyası: stations/<ad>.toml + stations/local.toml + pyproject.toml [tool.asl]
    try:
        station = Station.load(args.station)
        station.check(station.channels())               # dosya projeyle uyumlu mu (hiçbir şey açılmaz)
    except StationError as error:
        print(error)
        return 2

    # 2. İstasyon hazır mı (asl station check); değilse hazırla (asl station apply)
    differences = check(station)
    for item in differences:
        print(item)
    if differences:
        if not args.apply:
            print(f"istasyon hazır değil: python build_bench.py {args.station} --apply  "
                  f"(ya da asl station apply {args.station})")
            return 1
        left = apply(station)                           # her adımı yazar; doğru olanı tekrar yapmaz
        if left:
            print("hâlâ farklı:", *left, sep="\n  ")
            return 1

    # 3. Bench: istasyon dosyasının bench'i (pyproject [tool.asl] bench = DevBench) ya da düz Bench
    bench = Bench.for_station(station)
    with bench:                                         # open(): adaptörler, Comm, güç, düğümler, DUT
        print("adaptörler:", ", ".join(bench.adapters_by_name))
        print("güç:", type(bench.power).__name__, "| operatör:", "popup" if station.manual else "konsol")

        bench.reset()                                   # temiz başlangıç (bir testin başı gibi)
        bench.dut.ensure(State.OPERATIONAL)             # gerekirse güç verir, çalışır duruma gelmesini bekler
        report = data_report()
        mark = report.rx_history.mark()
        bench.comm.send(data_request(item=5))
        rec = bench.comm.wait_for(report, lambda r: r.item == 5, timeout=1.0, after=mark)
        print("data_report:", None if rec is None else rec.snapshot().value)
        print("IBIT:", "geçti" if bench.dut.run_ibit(timeout=2.0).passed else "kaldı")
        bench.end_test()                                # testin yaptığı geri alınır
    return 0                                            # with bloğu bench'i kapatır


if __name__ == "__main__":
    sys.exit(main())
