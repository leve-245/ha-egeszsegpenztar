# Egészségpénztár a Home Assistantban

Magyar egészségpénztári egyenlegek szenzorként, költéskor eseménnyel. Nem hivatalos projekt, egyik pénztárhoz sincs köze. Csak olvas.

| Pénztár | Állapot |
| --- | --- |
| Gondoskodás | Működik. Tagi azonosító vagy e-mail és jelszó kell hozzá. Egy valódi tagsággal kipróbálva (2026. december). |
| Prémium | Még nincs. A kétfaktoros belépéshez (hitelesítő alkalmazás) a kódszámítás már kész, a portál lekérdezéséhez tesztelő tag kell. |
| OTP, Patika, Új Pillér, Allianz, Generali, IZYS, Életút, Vasutas, Vitamin | Még nincs. Tesztelő tag kell hozzájuk. |

## Telepítés (béta)

1. HACS → jobb felső menü → Egyéni tárolók: `https://github.com/leve-245/ha-egeszsegpenztar`, típus: Integráció.
2. Töltsd le az Egészségpénztárt, a verziónál a `0.0.2-beta` kiadást választva, majd indítsd újra a Home Assistantot.
3. Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → Egészségpénztár.

## Entitások

Szabad egyenleg, ebből önsegélyező, kihasznált és kihasználatlan adókedvezmény, még befizethető adókedvezménnyel, havi és éves költés és
jóváírás, utolsó változás, utolsó tétel, utolsó lekérdezés, frissítés gomb, és a **Tranzakció** esemény: `spending` vagy `top_up`,
`amount`, `balance`, `date`, és ha be van kapcsolva, `name` attribútummal.

Az **Utolsó tétel** `items` attribútuma a számlatörténet: legfeljebb 20 tétel dátummal, összeggel és az utána maradt egyenleggel.

### Tételek neve

A patika vagy rendelő neve egészségügyi adat, ezért alapból nem látszik, és mentésre sem kerül. Bekapcsolható: Beállítások → Eszközök és
szolgáltatások → Egészségpénztár → Beállítások. Kikapcsoláskor a már mentett nevek is törlődnek.

## Hogyan működik

- 6 óránként egyszer belép, lekéri az egyenleget, kilép. Hiba után óránként próbálja újra, és addig az utolsó egyenleg marad, a Home Assistant újraindítása után is.
- A portál az utolsó 5 tételt adja. Ezeket megőrzi, így a történet idővel hosszabb lesz (legfeljebb 100 tétel).
- A korábbi egyenlegeket a mostaniból számolja vissza. Ha két lekérdezés között 5 vagy több új tétel jött, a történet újrakezdődik.
- Minden új tételről külön esemény jön. Ha a tételek összege nem adja ki az egyenleg változását, egy esemény jön az egész különbséggel.
- A havi költés a tételekből jön, a telepítés előttiekkel együtt. Ha a hónap eleje már nem látszik, az összeg a valósnál kisebb lehet.
- Visszautasított belépés után nem próbálkozik tovább (újraindítás után sem), hanem jelszót kér, hogy a fiók ne tiltódjon le.
- Ha nem derül ki, hogy a jelszó vagy a portál hibás, 6 óránként próbálkozik, és a harmadik ilyen után kér jelszót.
- Robotellenőrzést nem kerül meg: ha a portál kér, vagy nem derül ki, hogy kér-e, hibát jelez, és a jelszót el sem küldi.
- A jelszót a Home Assistant tárolja, titkosítás nélkül, és a mentésekbe is bekerül. Naplóba és diagnosztikába nem.
- A diagnosztika csak a válasz szerkezetét és a tételek fajtáját tartalmazza, összegek, nevek és dátumok nélkül.

## Hitelesítő kódot kérő pénztárak

Beállításkor választható, és az Újrakonfigurálással később is cserélhető:

- **A Home Assistant számolja:** a hitelesítő kulcs a jelszó mellett tárolódik, az egyenleg magától frissül. Aki a Home Assistanthoz vagy a
  mentéseihez hozzáfér, mindkettőt megkapja.
- **Kézzel írod be:** a kulcs nem kerül a Home Assistantba. Az egyenleg csak akkor frissül, amikor a kártyán vagy a „Hitelesítő kód” mezőben
  új kódot adsz meg, ezért a költési esemény is csak akkor jön.

Egyelőre egyik működő pénztár sem kér ilyen kódot.

## Új pénztár hozzáadása

1. `custom_components/egeszsegpenztar_hu/funds/<penztar>.py`: egy osztály `fetch()` metódussal, ami `Balance`-t ad vissza,
   és a `LoginRejected`, `CaptchaRequired`, `PortalError` kivételeket használja (`funds/common.py`).
2. Egy sor a `FUNDS` szótárban (`funds/__init__.py`). A beállító űrlap magától felajánlja.
3. Ha a portál hitelesítő alkalmazás kódját kéri: `totp=True` a `FUNDS`-ban. A kliens negyedik paramétere egy függvény:
   `await get_code()` adja a kódot, akár a Home Assistant számolja, akár kézzel írták be. Belépésenként egyszer hívd.
4. Teszt a `tests/test_gondoskodas.py` mintájára, kitalált adatokkal.

A számlatételeket a `Balance.items` listában add át, a legújabbal kezdve. Nem kötelező: nélkülük a költés az egyenleg változásából jön.

## Kártya

Az integrációval együtt települ és frissül, külön másolni nem kell. Szerkesztésnél keresd az **Egészségpénztár** kártyát, vagy: `type: custom:egeszsegpenztar-card`.
Ha korábban kézzel másoltad a `www` mappába, az erőforrás magától átáll az új helyre, a régi fájl törölhető.
YAML-ben vezetett erőforráslistánál is betöltődik, felvenni nem kell.
Minden tagság külön kártyán jelenik meg. Ha csak egy kell, válaszd ki a szerkesztőben (`device_id`).
Az utolsó 5 tétel is látszik rajta; az `items` ennyit mutat, `0`-val elrejthető.

## Teszt

`pip install pytest-homeassistant-custom-component`, majd `pytest`. A kártya tesztje: `node --test tests/card.test.mjs`.
