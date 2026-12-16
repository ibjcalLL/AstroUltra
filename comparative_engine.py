"""Comparative astrology, KP, numerology and palmistry calculation engine.

Astrological outputs are traditional-system calculations and interpretations, not
scientifically validated forecasts. Birth timestamps are accepted to one-second
resolution; this is not a promise of one-second event-prediction accuracy.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from math import floor
from threading import RLock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

_ENGINE_LOCK = RLock()
VIMSHOTTARI = [
    ("Ketu", 7), ("Venus", 20), ("Sun", 6), ("Moon", 10),
    ("Mars", 7), ("Rahu", 18), ("Jupiter", 16), ("Saturn", 19),
    ("Mercury", 17),
]
NAKSHATRA_SPAN = 360.0 / 27.0
SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
         "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
PLANETS = [
    ("Sun", 0), ("Moon", 1), ("Mercury", 2), ("Venus", 3),
    ("Mars", 4), ("Jupiter", 5), ("Saturn", 6), ("Uranus", 7),
    ("Neptune", 8), ("Pluto", 9),
]
VEDIC_PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
NAKSHATRAS = [
    "Ashwini","Bharani","Krittika","Rohini","Mrigashira","Ardra","Punarvasu",
    "Pushya","Ashlesha","Magha","Purva Phalguni","Uttara Phalguni","Hasta",
    "Chitra","Swati","Vishakha","Anuradha","Jyeshtha","Mula",
    "Purva Ashadha","Uttara Ashadha","Shravana","Dhanishta","Shatabhisha",
    "Purva Bhadrapada","Uttara Bhadrapada","Revati",
]
SIGN_RULERS = ["Mars","Venus","Mercury","Moon","Sun","Mercury",
               "Venus","Mars","Jupiter","Saturn","Saturn","Jupiter"]
WEEKDAY_LORDS = ["Moon","Mars","Mercury","Jupiter","Venus","Saturn","Sun"]
ASPECTS = [(0, "conjunction", 8), (60, "sextile", 5), (90, "square", 7),
           (120, "trine", 7), (180, "opposition", 8)]

def _swe():
    try:
        import swisseph as swe
        return swe
    except ImportError as exc:
        raise RuntimeError(
            "The astronomy engine is not installed. Install the server dependency "
            "'pyswisseph' and configure its commercial/AGPL licensing before release."
        ) from exc

def _norm(value):
    return float(value) % 360.0

def _angle_distance(a, b):
    return abs((float(a) - float(b) + 180.0) % 360.0 - 180.0)

def _sign(longitude):
    index = int(_norm(longitude) // 30)
    return {"sign": SIGNS[index], "index": index,
            "degree": round(_norm(longitude) % 30.0, 6)}

def _datetime_input(birth_date, birth_time, timezone_name, fold=0):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(birth_date)):
        raise ValueError("birth_date must use YYYY-MM-DD.")
    if not re.fullmatch(r"\d{2}:\d{2}:\d{2}", str(birth_time)):
        raise ValueError("birth_time must use HH:MM:SS (seconds required).")
    try:
        zone = ZoneInfo(str(timezone_name))
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Use a valid IANA timezone such as Asia/Kolkata.") from exc
    naive = datetime.combine(date.fromisoformat(birth_date), time.fromisoformat(birth_time))
    if fold not in (0, 1):
        raise ValueError("fold must be 0 or 1.")
    local = naive.replace(tzinfo=zone, fold=int(fold))
    # Reject nonexistent local wall times at daylight-saving transitions.
    round_trip = local.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
    if round_trip != naive:
        raise ValueError("That local birth time does not exist in the selected timezone.")
    return local, local.astimezone(timezone.utc)

def _julian_day(swe, utc_dt):
    hour = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600 + utc_dt.microsecond / 3.6e9
    return swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour)

def _planet_positions(swe, jd):
    result = {}
    flags = swe.FLG_MOSEPH | swe.FLG_SPEED
    for name, body in PLANETS:
        values, _ret = swe.calc_ut(jd, body, flags)
        result[name] = {"longitude": _norm(values[0]), "latitude": float(values[1]),
                        "speed_longitude": float(values[3])}
    node, _ret = swe.calc_ut(jd, swe.MEAN_NODE, flags)
    result["Rahu"] = {"longitude": _norm(node[0]), "latitude": float(node[1]),
                      "speed_longitude": float(node[3])}
    result["Ketu"] = {"longitude": _norm(node[0] + 180.0), "latitude": -float(node[1]),
                      "speed_longitude": float(node[3])}
    return result

def _house_data(swe, jd, latitude, longitude, system=b"P"):
    try:
        cusps, angles = swe.houses_ex(jd, latitude, longitude, system)
        return [float(v) for v in cusps], float(angles[0]), None
    except Exception:
        # Placidus can fail at extreme latitudes; retain chart with whole-sign fallback.
        cusps, angles = swe.houses_ex(jd, max(-65.0, min(65.0, latitude)), longitude, b"W")
        return [float(v) for v in cusps], float(angles[0]), "Placidus unavailable at this latitude; whole-sign fallback used."

def _house_from_cusps(longitude, cusps):
    values = [float(v) % 360.0 for v in cusps[:12]]
    target = _norm(longitude)
    for index, start in enumerate(values):
        end = values[(index + 1) % 12]
        span = (end - start) % 360.0
        offset = (target - start) % 360.0
        if offset < span or index == 11:
            return index + 1
    return 12

def _nakshatra(longitude):
    position = _norm(longitude) / NAKSHATRA_SPAN
    index = min(26, int(position))
    return {"index": index, "name": NAKSHATRAS[index],
            "pada": int((position - index) * 4) + 1,
            "within_degrees": (position - index) * NAKSHATRA_SPAN}

def _lord_at(position, total_span, starting_lord):
    start_index = next(i for i, item in enumerate(VIMSHOTTARI) if item[0] == starting_lord)
    cursor = 0.0
    for offset in range(9):
        lord, years = VIMSHOTTARI[(start_index + offset) % 9]
        span = total_span * years / 120.0
        if position < cursor + span or offset == 8:
            return lord, max(0.0, position - cursor), span
        cursor += span
    return VIMSHOTTARI[(start_index + 8) % 9][0], 0.0, total_span

def _vimshottari_lords(longitude):
    nak = _nakshatra(longitude)
    start = nak["index"] % 9
    star_lord = VIMSHOTTARI[start][0]
    within = nak["within_degrees"]
    sub_lord, within_sub, sub_span = _lord_at(within, NAKSHATRA_SPAN, star_lord)
    sub_sub_lord, _nested, _nested_span = _lord_at(within_sub, sub_span, sub_lord)
    return {"star_lord": star_lord, "sub_lord": sub_lord,
            "sub_sub_lord": sub_sub_lord, "nakshatra": nak["name"],
            "pada": nak["pada"],
            "star_position_fraction": round(within / NAKSHATRA_SPAN, 8)}

def _planet_house(longitude, ascendant):
    return int((_norm(longitude) - _norm(ascendant)) // 30) % 12 + 1

def _western_aspects(positions):
    found = []
    names = [name for name, _ in PLANETS]
    for i, left in enumerate(names):
        for right in names[i+1:]:
            distance = _angle_distance(positions[left]["longitude"], positions[right]["longitude"])
            for exact, label, orb in ASPECTS:
                delta = abs(distance - exact)
                if delta <= orb:
                    found.append({"between": [left, right], "aspect": label,
                                  "orb_degrees": round(delta, 4)})
                    break
    return found

def _vedic_aspects(positions, ascendant):
    aspects = []
    for planet in VEDIC_PLANETS:
        house = _planet_house(positions[planet]["longitude"], ascendant)
        targets = {7}
        if planet == "Mars": targets.update((4, 8))
        if planet == "Jupiter": targets.update((5, 9))
        if planet == "Saturn": targets.update((3, 10))
        for target in sorted(targets):
            aspects.append({"planet": planet, "from_house": house,
                            "to_house": (house + target - 1) % 12 + 1,
                            "traditional_offset": target})
    return aspects

def _jaimini_rashi_drishti(positions):
    movable = {0, 3, 6, 9}
    fixed = {1, 4, 7, 10}
    dual = {2, 5, 8, 11}
    result = []
    for planet, values in positions.items():
        source = _sign(values["longitude"])["index"]
        if source in movable:
            targets = fixed
        elif source in fixed:
            targets = movable
        else:
            targets = dual
        aspects = [SIGNS[t] for t in sorted(targets)
                   if min((source-t) % 12, (t-source) % 12) > 1]
        result.append({"planet": planet, "sign": SIGNS[source], "aspects_signs": aspects})
    return result

def _chara_karakas(positions):
    ranked = sorted(
        ((positions[name]["longitude"] % 30.0, name) for name in VEDIC_PLANETS),
        reverse=True
    )
    labels = ["Atmakaraka", "Amatyakaraka", "Bhratrukaraka", "Matrukaraka",
              "Putrakaraka", "Gnatikaraka", "Darakaraka"]
    return [{"karaka": label, "planet": ranked[i][1],
             "within_sign_degree": round(ranked[i][0], 5)}
            for i, label in enumerate(labels)]

def _annual_solar_return(swe, natal_sun, target_year):
    # Newton iteration around the birthday season; Swiss Ephemeris supplies daily speed.
    jd = swe.julday(int(target_year), 1, 1, 0)
    start_lon = _planet_positions(swe, jd)["Sun"]["longitude"]
    jd += ((natal_sun - start_lon) % 360.0) / 0.98564736
    for _ in range(10):
        sun = _planet_positions(swe, jd)["Sun"]
        delta = ((natal_sun - sun["longitude"] + 180.0) % 360.0) - 180.0
        speed = sun["speed_longitude"] or 0.98564736
        jd += delta / speed
        if abs(delta) < 1e-8:
            break
    return jd

def _julian_to_utc(swe, jd):
    year, month, day, hour = swe.revjul(jd)
    whole = int(hour * 3600 + 1e-7)
    h, rem = divmod(whole, 3600)
    minute, second = divmod(rem, 60)
    return datetime(int(year), int(month), int(day), int(h), int(minute), int(second), tzinfo=timezone.utc)

def _astrology(swe, jd, latitude, longitude, positions, birth_local, target_year):
    tropical_cusps, tropical_asc, house_note = _house_data(swe, jd, latitude, longitude, b"P")
    lahiri_mode = getattr(swe, "SIDM_LAHIRI", 1)
    swe.set_sid_mode(lahiri_mode)
    lahiri_ayanamsa = float(swe.get_ayanamsa_ut(jd))
    fagan_mode = getattr(swe, "SIDM_FAGAN_BRADLEY", 0)
    swe.set_sid_mode(fagan_mode)
    fagan_ayanamsa = float(swe.get_ayanamsa_ut(jd))
    kp_mode = getattr(swe, "SIDM_KRISHNAMURTI", 5)
    swe.set_sid_mode(kp_mode)
    kp_ayanamsa = float(swe.get_ayanamsa_ut(jd))
    swe.set_sid_mode(lahiri_mode)
    sidereal = {name: {**value, "longitude": _norm(value["longitude"] - lahiri_ayanamsa)}
                for name, value in positions.items()}
    fagan = {name: {**value, "longitude": _norm(value["longitude"] - fagan_ayanamsa)}
             for name, value in positions.items()}
    kp = {name: {**value, "longitude": _norm(value["longitude"] - kp_ayanamsa)}
          for name, value in positions.items()}
    sidereal_asc = _norm(tropical_asc - lahiri_ayanamsa)
    fagan_asc = _norm(tropical_asc - fagan_ayanamsa)
    kp_asc = _norm(tropical_asc - kp_ayanamsa)
    western_houses = [{"house": i+1, "cusp": round(_norm(c), 6), "sign": _sign(c)["sign"]}
                      for i, c in enumerate(tropical_cusps[:12])]
    parashari = {
        "method": "Parashari Vedic (Lahiri sidereal, whole-sign houses)",
        "ayanamsa_degrees": round(lahiri_ayanamsa, 6),
        "ascendant": _sign(sidereal_asc),
        "planetary_positions": {n: {**_sign(v["longitude"]),
                                    "house": _planet_house(v["longitude"], sidereal_asc)}
                                for n, v in sidereal.items()},
        "graha_drishti": _vedic_aspects(sidereal, sidereal_asc),
        "themes": ["tradition", "life-structure", "planetary-periods"],
    }
    jaimini = {
        "method": "Jaimini Chara Karaka and Rashi Drishti framework",
        "chara_karakas": _chara_karakas(sidereal),
        "ascendant_sign": _sign(sidereal_asc)["sign"],
        "rashi_drishti_rule": "Movable signs aspect fixed signs except adjacent; fixed signs aspect movable signs except adjacent; dual signs aspect other dual signs.",
        "rashi_drishti": _jaimini_rashi_drishti(sidereal),
        "themes": ["roles", "relationships", "life-direction"],
    }
    annual_jd = _annual_solar_return(swe, positions["Sun"]["longitude"], int(target_year))
    annual_positions = _planet_positions(swe, annual_jd)
    annual_cusps, annual_asc, annual_note = _house_data(swe, annual_jd, latitude, longitude, b"P")
    annual_asc_sidereal = _norm(annual_asc - lahiri_ayanamsa)
    annual_positions_sidereal = {n: {**v, "longitude": _norm(v["longitude"] - lahiri_ayanamsa)}
                                 for n, v in annual_positions.items()}
    annual_cusps_sidereal = [_norm(c-lahiri_ayanamsa) for c in annual_cusps]
    years_elapsed = max(0, int(target_year) - birth_local.year)
    muntha = (int(_sign(sidereal_asc)["index"]) + years_elapsed) % 12
    tajika = {
        "method": "Tajika Varshaphala (Lahiri sidereal annual solar-return chart)",
        "target_year": int(target_year),
        "solar_return_utc": _julian_to_utc(swe, annual_jd).isoformat(),
        "annual_ascendant": _sign(annual_asc_sidereal),
        "muntha_sign": SIGNS[muntha],
        "annual_sun_house": _house_from_cusps(annual_positions_sidereal["Sun"]["longitude"], annual_cusps_sidereal),
        "house_note": annual_note,
        "annual_planetary_positions": {n: {**_sign(v["longitude"]), "house": _house_from_cusps(v["longitude"], annual_cusps_sidereal)} for n, v in annual_positions_sidereal.items()},
        "themes": ["annual-cycle", "yearly-focus"],
    }
    western = {
        "method": "Western Tropical (Placidus houses)",
        "ascendant": _sign(tropical_asc),
        "houses": western_houses,
        "planetary_positions": {n: {**_sign(v["longitude"]),
                                    "house": _house_from_cusps(v["longitude"], tropical_cusps)}
                                for n, v in positions.items()},
        "major_aspects": _western_aspects(positions),
        "themes": ["psychological-symbolism", "aspects", "life-areas"],
    }
    hellenistic = {
        "method": "Hellenistic Tropical (Whole Sign houses and sect)",
        "ascendant_sign": _sign(tropical_asc)["sign"],
        "sect": "day" if _norm(positions["Sun"]["longitude"] - tropical_asc) >= 180 else "night",
        "planetary_signs_and_houses": {n: {**_sign(v["longitude"]),
                                           "house": _planet_house(v["longitude"], tropical_asc)}
                                       for n, v in positions.items()},
        "house_rulers": {str(i+1): SIGN_RULERS[(_sign(tropical_asc)["index"] + i) % 12]
                         for i in range(12)},
        "themes": ["sect", "whole-sign-topics", "traditional-rulership"],
    }
    fagan_method = {
        "method": "Sidereal Fagan-Bradley (Placidus houses)",
        "ayanamsa_degrees": round(fagan_ayanamsa, 6),
        "ascendant": _sign(fagan_asc),
        "planetary_positions": {n: {**_sign(v["longitude"]),
                                    "house": _house_from_cusps(v["longitude"], [_norm(c-fagan_ayanamsa) for c in tropical_cusps])}
                                for n, v in fagan.items()},
        "themes": ["sidereal-comparison", "ayanamsa-sensitivity"],
    }
    return [parashari, jaimini, tajika, western, hellenistic, fagan_method], {
        "lahiri": lahiri_ayanamsa, "fagan_bradley": fagan_ayanamsa,
        "kp": kp_ayanamsa, "kp_positions": kp, "kp_asc": kp_asc,
        "western_cusps": tropical_cusps, "house_note": house_note,
    }

def _kp_analysis(swe, jd, kp_positions, kp_asc, tropical_cusps, kp_ayanamsa, weekday_index=None):
    planet_lords = {name: _vimshottari_lords(value["longitude"])
                    for name, value in kp_positions.items()}
    cusps = []
    for i, cusp in enumerate(tropical_cusps[:12]):
        cusps.append({"house": i+1, "longitude": round(_norm(cusp-kp_ayanamsa), 6),
                      "sign": _sign(cusp-kp_ayanamsa)["sign"],
                      **_vimshottari_lords(cusp-kp_ayanamsa)})
    significators = {}
    for name, value in kp_positions.items():
        house = _house_from_cusps(value["longitude"],
                                  [_norm(c-kp_ayanamsa) for c in tropical_cusps])
        owned = [i+1 for i, ruler in enumerate(SIGN_RULERS)
                 if ruler == name]
        significators[name] = {"occupies_house": house,
                               "owns_sign_houses": owned,
                               "primary_house_links": sorted(set([house] + owned))}
    moon = kp_positions["Moon"]
    asc_lords = _vimshottari_lords(kp_asc)
    moon_lords = _vimshottari_lords(moon["longitude"])
    weekday = _julian_weekday(swe, jd) if weekday_index is None else int(weekday_index)
    ruling = {"weekday_lord": WEEKDAY_LORDS[weekday],
              "ascendant_sign_lord": SIGN_RULERS[_sign(kp_asc)["index"]],
              "ascendant_star_lord": asc_lords["star_lord"],
              "moon_sign_lord": SIGN_RULERS[_sign(moon["longitude"])["index"]],
              "moon_star_lord": moon_lords["star_lord"]}
    return [
        {"method": "KP Stellar Lord (Nakshatra lord)", "planet_lords": planet_lords, "themes": ["stellar-rulership", "planetary-signification"]},
        {"method": "KP Sub-Lord and Sub-Sub-Lord", "planet_sub_lords": planet_lords, "themes": ["subdivision", "event-discrimination"]},
        {"method": "KP Placidus Cuspal Sub-Lords", "cuspal_sub_lords": cusps, "themes": ["house-cusps", "sub-lord-analysis"]},
        {"method": "KP Planetary House Significators (occupancy and ownership)", "house_significators": significators, "themes": ["house-signification", "topic-comparison"]},
        {"method": "KP Ruling Planets", "ruling_planets": ruling, "themes": ["ruling-planets", "timing-context"]},
    ]

def _julian_weekday(swe, jd):
    return int((floor(jd + 1.5)) % 7)

def _reduce_number(value, preserve_master=True):
    n = abs(int(value))
    while n > 9 and not (preserve_master and n in (11, 22, 33)):
        n = sum(int(ch) for ch in str(n))
    return n

def _pythagorean_name(name):
    total = sum((ord(ch.upper()) - 65) % 9 + 1 for ch in str(name) if "A" <= ch.upper() <= "Z")
    return {"value": _reduce_number(total), "compound": total}

def _chaldean_name(name):
    groups = {1:"AIJQY", 2:"BKR", 3:"CGLS", 4:"DMT", 5:"EHNX",
              6:"UVW", 7:"OZ", 8:"FP"}
    total = 0
    for ch in str(name).upper():
        for value, letters in groups.items():
            if ch in letters:
                total += value
                break
    return {"value": _reduce_number(total), "compound": total}

def _number_symbolism(value):
    meanings = {
        1: "initiative, independence and beginnings",
        2: "cooperation, sensitivity and balance",
        3: "expression, learning and creativity",
        4: "structure, patience and practical effort",
        5: "adaptability, movement and curiosity",
        6: "responsibility, care and harmony",
        7: "reflection, study and inner inquiry",
        8: "organization, ambition and material management",
        9: "completion, compassion and broad perspective",
        11: "inspiration and heightened sensitivity (master-number tradition)",
        22: "large-scale building and practical vision (master-number tradition)",
        33: "service, teaching and compassion (master-number tradition)",
    }
    return meanings.get(int(value), "traditional number symbolism")

def _numerology(full_name, birth_date):
    digits = [int(ch) for ch in birth_date if ch.isdigit()]
    day = int(birth_date[8:10])
    full_total = sum(digits)
    mulank = _reduce_number(day, preserve_master=False)
    bhagyank = _reduce_number(full_total, preserve_master=False)
    life_path = _reduce_number(full_total, preserve_master=True)
    pyth = _pythagorean_name(full_name)
    chald = _chaldean_name(full_name)
    grid = {str(n): 0 for n in range(1, 10)}
    for digit in digits:
        if digit:
            grid[str(digit)] += 1
    return [
        {"method": "Pythagorean Name Numerology", "name_number": pyth["value"],
         "compound_number": pyth["compound"], "traditional_reading": _number_symbolism(pyth["value"]),
         "themes": ["expression", "communication"]},
        {"method": "Chaldean Name Numerology", "name_number": chald["value"],
         "compound_number": chald["compound"], "traditional_reading": _number_symbolism(chald["value"]),
         "themes": ["name-vibration", "traditional-number-symbolism"]},
        {"method": "Pythagorean Life Path", "life_path": life_path,
         "traditional_reading": _number_symbolism(life_path),
         "themes": ["life-direction", "personal-cycle"]},
        {"method": "Indian/Vedic Mulank and Bhagyank", "mulank": mulank,
         "bhagyank": bhagyank, "mulank_reading": _number_symbolism(mulank),
         "bhagyank_reading": _number_symbolism(bhagyank),
         "themes": ["birth-number", "destiny-number"]},
        {"method": "Lo Shu Birth Grid", "grid": [
            [grid["4"], grid["9"], grid["2"]],
            [grid["3"], grid["5"], grid["7"]],
            [grid["8"], grid["1"], grid["6"]]],
         "missing_numbers": [int(n) for n, count in grid.items() if count == 0],
         "repeated_numbers": {n: count for n, count in grid.items() if count > 1},
         "themes": ["number-patterns", "traditional-grid-symbolism"]},
    ]

def _palmistry(observations):
    obs = dict(observations or {})
    valid = {
        "hand_shape": {"earth", "air", "fire", "water"},
        "finger_length": {"short", "balanced", "long"},
        "thumb_style": {"flexible", "balanced", "firm"},
        "dominant_hand": {"left", "right"},
    }
    for field, allowed in valid.items():
        if obs.get(field) is not None and not str(obs.get(field)).strip():
            obs.pop(field, None)
        value = obs.get(field)
        if value is not None:
            obs[field] = str(value).lower()
            if obs[field] not in allowed:
                raise ValueError("Invalid palmistry observation for " + field + ".")
    mounts_allowed = {"low", "balanced", "prominent"}
    lines_allowed = {"faint", "clear", "deep", "chained", "broken", "curved", "straight"}
    mounts = obs.get("mounts", {})
    lines = obs.get("lines", {})
    if not isinstance(mounts, dict) or not isinstance(lines, dict):
        raise ValueError("Palmistry mounts and lines must be objects.")
    if any(str(k).lower() not in {"jupiter","saturn","apollo","sun","mercury","venus","moon","upper_mars","lower_mars","mars"} for k in mounts):
        raise ValueError("Use recognized palm mount names.")
    mounts = {str(k): str(v).lower() for k, v in mounts.items()}
    lines = {str(k): str(v).lower() for k, v in lines.items()}
    if any(v not in mounts_allowed for v in mounts.values()):
        raise ValueError("Mount values must be low, balanced or prominent.")
    if any(str(k).lower() not in {"heart","head","life","fate","sun","apollo","mercury","health","travel","relationship","marriage"} for k in lines):
        raise ValueError("Use recognized major/minor palm line names.")
    if any(v not in lines_allowed for v in lines.values()):
        raise ValueError("Line values must be faint, clear, deep, chained, broken, curved, straight.")
    hand_reading = {
        "earth": "square palm and comparatively short fingers: practical, grounded symbolism",
        "air": "square or rectangular palm and longer fingers: thoughtful, analytical symbolism",
        "fire": "longer palm and shorter fingers: energetic, action-oriented symbolism",
        "water": "long palm and longer fingers: sensitive, imaginative symbolism",
    }
    finger_reading = {
        "short": "traditional symbolism of directness and preference for action",
        "balanced": "traditional symbolism of proportion and moderation",
        "long": "traditional symbolism of detail, observation and deliberation",
    }
    thumb_reading = {
        "flexible": "traditional symbolism of adaptability and openness",
        "balanced": "traditional symbolism of balanced will and judgement",
        "firm": "traditional symbolism of resolve and persistence",
    }
    mount_meanings = {
        "jupiter":"aspiration and leadership", "saturn":"discipline and responsibility",
        "apollo":"creativity and appreciation", "sun":"creativity and recognition",
        "mercury":"communication and adaptability", "venus":"affection and warmth",
        "moon":"imagination and intuition", "mars":"courage and resilience",
        "upper_mars":"composure under pressure", "lower_mars":"initiative and assertiveness",
    }
    level_meanings = {
        "prominent":"more emphasized in traditional symbolism",
        "balanced":"moderate or balanced emphasis in traditional symbolism",
        "low":"less emphasized in traditional symbolism",
    }
    line_meanings = {
        "clear":"traditionally read as a more direct or clearly expressed theme",
        "deep":"traditionally read as concentrated emphasis",
        "faint":"traditionally read as a subtle or less emphasized theme",
        "chained":"traditionally read as varied or changeable expression",
        "broken":"traditionally read as a symbolic transition, never a literal prediction",
        "curved":"traditionally read as expressive or intuitive style",
        "straight":"traditionally read as direct or practical style",
    }
    mount_readings = {
        str(name): mount_meanings.get(str(name).lower(), "traditional palm symbolism") + "; " +
                   level_meanings[level]
        for name, level in mounts.items()
    }
    line_readings = {
        str(name): line_meanings[level]
        for name, level in lines.items()
    }
    major = {k:v for k,v in lines.items() if str(k).lower() in ("heart","head","life","fate")}
    minor = {k:v for k,v in lines.items() if str(k).lower() not in ("heart","head","life","fate")}
    return [
        {"method": "1. Elemental Hand Shape", "observation": obs.get("hand_shape", "not supplied"),
         "traditional_reading": hand_reading.get(obs.get("hand_shape"), "Provide a hand-shape observation."),
         "themes": ["practicality"] if obs.get("hand_shape") == "earth" else ["analysis"] if obs.get("hand_shape") == "air" else ["initiative"] if obs.get("hand_shape") == "fire" else ["imagination"] if obs.get("hand_shape") == "water" else []},
        {"method": "2. Finger Proportions and Thumb", "finger_length": obs.get("finger_length", "not supplied"),
         "thumb_style": obs.get("thumb_style", "not supplied"),
         "finger_reading": finger_reading.get(obs.get("finger_length"), "No finger proportion supplied."),
         "thumb_reading": thumb_reading.get(obs.get("thumb_style"), "No thumb observation supplied."),
         "themes": ["adaptability"] if obs.get("thumb_style") == "flexible" else ["resolve"] if obs.get("thumb_style") == "firm" else ["balance"]},
        {"method": "3. Mounts of the Palm", "mount_observations": mounts,
         "traditional_readings": mount_readings,
         "traditional_reading": "Mount prominence is interpreted symbolically, not as a measurement of ability.",
         "themes": ["motivation", "social-style"]},
        {"method": "4. Major Lines (Heart, Head, Life, Fate)", "line_observations": major,
         "traditional_readings": {k:line_readings[k] for k in major},
         "traditional_reading": "The life line is not a lifespan or health indicator.",
         "themes": ["relationships", "thinking-style", "change"]},
        {"method": "5. Minor Lines and Markings", "line_observations": minor,
         "traditional_readings": {k:line_readings[k] for k in minor},
         "traditional_reading": "Minor-line interpretations vary widely among palmistry schools; missing observations are not negative signs.",
         "themes": ["creativity", "communication"]},
    ]

def _themes(astrology, kp, numerology, palmistry):
    groups = {
        "astrology": astrology, "kp_astrology": kp,
        "numerology": numerology, "palmistry": palmistry,
    }
    theme_sources = {}
    for discipline, methods in groups.items():
        for theme in set(theme for method in methods for theme in method.get("themes", [])):
            theme_sources.setdefault(theme, []).append(discipline)
    return [{"theme": theme, "disciplines_reporting": len(sources),
             "disciplines": sorted(sources)}
            for theme, sources in sorted(theme_sources.items(),
                                         key=lambda item: (-len(item[1]), item[0]))]


def _time_sensitivity(swe, jd, latitude, longitude, base_positions,
                      tropical_asc, tropical_cusps, lahiri_ayanamsa, kp_ayanamsa):
    # Compare the exact entered second with the immediately following second.
    after = jd + 1.0 / 86400.0
    p_before, p_after = base_positions, _planet_positions(swe, after)
    cusps_after, asc_after, _note = _house_data(swe, after, latitude, longitude, b"P")
    swe.set_sid_mode(getattr(swe, "SIDM_LAHIRI", 1))
    lahiri_after = float(swe.get_ayanamsa_ut(after))
    swe.set_sid_mode(getattr(swe, "SIDM_KRISHNAMURTI", 5))
    kp_after = float(swe.get_ayanamsa_ut(after))
    lahiri_asc_before = _norm(tropical_asc - lahiri_ayanamsa)
    lahiri_asc_after = _norm(asc_after - lahiri_after)
    kp_asc_before = _norm(tropical_asc - kp_ayanamsa)
    kp_asc_after = _norm(asc_after - kp_after)
    changes = {}
    for name in ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu"):
        changes[name] = round(_angle_distance(p_before[name]["longitude"], p_after[name]["longitude"]) * 3600, 6)
    planet_sub_changes = {}
    for name in ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu", "Ketu"):
        before_lord = _vimshottari_lords(_norm(p_before[name]["longitude"] - kp_ayanamsa))["sub_lord"]
        after_lord = _vimshottari_lords(_norm(p_after[name]["longitude"] - kp_after))["sub_lord"]
        if before_lord != after_lord:
            planet_sub_changes[name] = {"from": before_lord, "to": after_lord}
    cusp_sub_changes = []
    for index, (before_cusp, after_cusp) in enumerate(zip(tropical_cusps[:12], cusps_after[:12]), 1):
        before_lord = _vimshottari_lords(_norm(before_cusp-kp_ayanamsa))["sub_lord"]
        after_lord = _vimshottari_lords(_norm(after_cusp-kp_after))["sub_lord"]
        if before_lord != after_lord:
            cusp_sub_changes.append({"house": index, "from": before_lord, "to": after_lord})
    return {
        "input_resolution_seconds": 1,
        "comparison_interval_seconds": 1,
        "ascendant_shift_arcseconds_per_second": round(_angle_distance(tropical_asc, asc_after) * 3600, 6),
        "planetary_longitude_shift_arcseconds_per_second": changes,
        "ascendant_sign_changes_across_one_second": _sign(tropical_asc)["sign"] != _sign(asc_after)["sign"],
        "lahiri_sidereal_ascendant_sign_changes": _sign(lahiri_asc_before)["sign"] != _sign(lahiri_asc_after)["sign"],
        "kp_ascendant_sub_lord_changes": {
            "from": _vimshottari_lords(kp_asc_before)["sub_lord"],
            "to": _vimshottari_lords(kp_asc_after)["sub_lord"],
        },
        "planet_sign_changes_across_one_second": {
            name: _sign(p_before[name]["longitude"])["sign"] != _sign(p_after[name]["longitude"])["sign"]
            for name in ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu")
        },
        "planetary_kp_sub_lord_changes": planet_sub_changes,
        "kp_cuspal_sub_lord_changes": cusp_sub_changes,
        "interpretation": "This compares the chart at the entered second with the next second, including sidereal ascendant and KP sub-lord boundaries. It measures calculation sensitivity, not the timing or accuracy of future events.",
    }

def comparative_reading(payload):
    """Calculate four disciplines and return a comparative, non-probabilistic report."""
    full_name = str(payload.get("full_name", "")).strip()
    if not full_name or len(full_name) > 120:
        raise ValueError("Enter a name of 1 to 120 characters for name numerology.")
    birth_date = str(payload.get("birth_date", ""))
    birth_time = str(payload.get("birth_time", ""))
    timezone_name = str(payload.get("timezone", ""))
    local, utc_dt = _datetime_input(birth_date, birth_time, timezone_name, payload.get("fold", 0))
    latitude, longitude = float(payload.get("latitude")), float(payload.get("longitude"))
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Latitude must be -90..90 and longitude -180..180.")
    target_year = int(payload.get("target_year") or date.today().year)
    if not 1800 <= target_year <= 2200:
        raise ValueError("target_year must be between 1800 and 2200.")
    swe = _swe()
    jd = _julian_day(swe, utc_dt)
    with _ENGINE_LOCK:
        positions = _planet_positions(swe, jd)
        tropical_cusps, tropical_asc, house_note = _house_data(swe, jd, latitude, longitude, b"P")
        astrology, context = _astrology(swe, jd, latitude, longitude, positions, local, target_year)
        kp = _kp_analysis(swe, jd, context["kp_positions"], context["kp_asc"],
                          context["western_cusps"], context["kp"], local.weekday())
        sensitivity = _time_sensitivity(swe, jd, latitude, longitude, positions,
                                         tropical_asc, tropical_cusps,
                                         context["lahiri"], context["kp"])
    numerology = _numerology(full_name, birth_date)
    palmistry = _palmistry(payload.get("palmistry", {}))
    return {
        "engine_version": "1.0.0",
        "calculation_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "birth_data": {"local_datetime": local.isoformat(), "utc_datetime": utc_dt.isoformat(),
                       "timezone": timezone_name, "latitude": latitude, "longitude": longitude,
                       "target_year": target_year, "time_precision_seconds": 1},
        "astrology_methods": astrology,
        "kp_methods": kp,
        "numerology_methods": numerology,
        "palmistry_methods": palmistry,
        "comparative_themes": _themes(astrology, kp, numerology, palmistry),
        "time_sensitivity": sensitivity,
        "calculation_notes": [
            "Astrology and palmistry are cultural/spiritual traditions, not scientifically established prediction methods.",
            "Planetary positions use the Swiss Ephemeris Moshier analytical ephemeris; house and ayanamsa choices are stated per method.",
            "The report compares symbolic indicators and does not output event probabilities or claim guaranteed outcomes.",
            "Palmistry is based only on manually supplied observations; no hand image is uploaded or retained.",
            "Birth details are calculated in memory and are not persisted by this endpoint.",
            house_note or "Placidus house calculation completed.",
        ],
    }
