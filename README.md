# Egészségpénztár a Home Assistantban

Magyar egészségpénztári egyenlegek szenzorként, költéskor eseménnyel. Nem hivatalos projekt, egyik pénztárhoz sincs köze. Csak olvas.

| Pénztár | Állapot |
| --- | --- |
| Gondoskodás | Működik. Tagi azonosító vagy e-mail és jelszó kell hozzá. Egy valódi tagsággal kipróbálva (2026. december). |
| Prémium | Még nincs. A belépőoldalán kétfaktoros kód mező is van, ezért kérdéses. |
| OTP, Patika, Új Pillér, Allianz, Generali, IZYS, Életút, Vasutas, Vitamin | Még nincs. Tesztelő tag kell hozzájuk. |

## Telepítés (béta)

1. HACS → jobb felső menü → Egyéni tárolók: `https://github.com/leve-245/ha-egeszsegpenztar`, típus: Integráció.
2. Töltsd le az Egészségpénztárt, a verziónál a `0.0.1-beta` kiadást választva, majd indítsd újra a Home Assistantot.
3. Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → Egészségpénztár.

## Entitások

Szabad egyenleg, ebből önsegélyező, kihasználatlan adókedvezmény, havi költés és jóváírás (a telepítéstől számolva), utolsó változás,
utolsó lekérdezés, frissítés gomb, és a **Tranzakció** esemény: `spending` vagy `top_up`, `amount` és `balance` attribútummal.

## Hogyan működik

- 6 óránként egyszer belép, lekéri az egyenleget, kilép. Hiba után óránként próbálja újra, és addig az utolsó egyenleg marad, a Home Assistant újraindítása után is.
- A költést az egyenleg változásából számolja, ezért két lekérdezés között a tételek összevonva látszanak.
- Visszautasított belépés után nem próbálkozik tovább (újraindítás után sem), hanem jelszót kér, hogy a fiók ne tiltódjon le.
- Ha nem derül ki, hogy a jelszó vagy a portál hibás, 6 óránként próbálkozik, és a harmadik ilyen után kér jelszót.
- Robotellenőrzést nem kerül meg: ha a portál kér, vagy nem derül ki, hogy kér-e, hibát jelez, és a jelszót el sem küldi.
- A jelszót a Home Assistant tárolja, titkosítás nélkül, és a mentésekbe is bekerül. Naplóba és diagnosztikába nem.
- A diagnosztika csak a válasz szerkezetét tartalmazza, összegek, nevek és dátumok nélkül.

## Új pénztár hozzáadása

1. `custom_components/egeszsegpenztar_hu/funds/<penztar>.py`: egy osztály `fetch()` metódussal, ami `Balance`-t ad vissza,
   és a `LoginRejected`, `CaptchaRequired`, `PortalError` kivételeket használja (`funds/common.py`).
2. Egy sor a `FUNDS` szótárban (`funds/__init__.py`). A beállító űrlap magától felajánlja.
3. Teszt a `tests/test_gondoskodas.py` mintájára, kitalált adatokkal.

Amit a Gondoskodás portálja még tud, de itt nincs bent: a `getegyenlegemoldal` válaszában a `szamlaforgalom` az utolsó 5 tételt adja
(`id`, `tipus`, `megnevezes`, `egyeb`, `datum`, `osszeg`, `konyvelt`). Ez egészségügyi adat, ezért csak külön bekapcsolva érdemes megjeleníteni.

## Kártya

`card/egeszsegpenztar-card.js`: másold a `www` mappába, vedd fel erőforrásként, majd `type: custom:egeszsegpenztar-card`.
Minden tagság külön kártyán jelenik meg. Ha csak egy kell, válaszd ki a szerkesztőben (`device_id`).

## Teszt

`pip install pytest-homeassistant-custom-component`, majd `pytest`. A kártya tesztje: `node --test tests/card.test.mjs`.
