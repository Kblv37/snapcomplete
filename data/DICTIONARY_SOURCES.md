# Public base dictionaries

The checked-in `en.txt`, `ru.txt`, and `uz.txt` files are compact base dictionaries. They can be refreshed with `python scripts/download_dicts.py`.

- English and Russian: [FrequencyWords](https://github.com/hermitdave/FrequencyWords), 2018 lists, pinned to commit `525f9b560de45753a5ea01069454e72e9aa541c6`; source files `content/2018/en/en_50k.txt` and `content/2018/ru/ru_50k.txt`. The data is licensed CC BY-SA 4.0. The downloader keeps up to 20,000 valid entries in source frequency order.
- Uzbek: [uzbek-net/uz-hunspell](https://github.com/uzbek-net/uz-hunspell), `uz_UZ.dic`, licensed GPL-3.0. This is a Hunspell word list, not a frequency list; the downloader keeps up to 20,000 valid entries in source order.

The small `words.txt` starter list is also checked in. Locally learned words and n-grams are stored in ignored `user_*.txt` files and may contain private names or terms.
