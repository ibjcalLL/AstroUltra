# All-in-One Comparative Prediction Workspace

The customer dashboard exposes a private, authenticated report combining four traditional disciplines. Birth inputs are calculated in memory; the report endpoint does not persist birth details.

## Included calculation methods

### Astrology — six methods
1. **Parashari Vedic:** Lahiri sidereal planetary positions, whole-sign houses and classical graha drishti.
2. **Jaimini:** Chara Karakas and Rashi Drishti.
3. **Tajika Varshaphala:** annual solar-return chart, annual ascendant, annual planetary placements and Muntha.
4. **Western Tropical:** tropical planetary positions, Placidus cusps and major aspects.
5. **Hellenistic:** tropical whole-sign houses, sect and traditional sign rulers.
6. **Sidereal Fagan-Bradley:** alternative ayanamsa comparison using Placidus houses.

### KP Astrology — five methods
1. Nakshatra/star lords.
2. Vimshottari-proportional sub-lords and sub-sub-lords.
3. Placidus cuspal sub-lords.
4. Planetary house/significators.
5. Ruling planets (weekday, ascendant and Moon rulers).

### Numerology — five methods
1. Pythagorean name number.
2. Chaldean name number.
3. Pythagorean life-path number.
4. Indian/Vedic Mulank and Bhagyank.
5. Lo Shu birth grid.

### Palmistry — five methods
1. Elemental hand-shape symbolism.
2. Finger proportions and thumb style.
3. Mount observations.
4. Major lines (heart, head, life and fate).
5. Minor lines and markings.

Palmistry observations are self-reported. No hand photograph is required or uploaded. A life-line reading is never represented as lifespan or medical advice.

Name numerology currently maps A–Z Latin letters; enter a Romanized spelling for Pythagorean and Chaldean name calculations.

## Birth time and one-second sensitivity
- Input format is local birth date YYYY-MM-DD and local time HH:MM:SS.
- Supply an IANA timezone such as Asia/Kolkata, plus the birthplace latitude and longitude.
- The backend converts the local timestamp to UTC and Julian Day while retaining one-second input resolution.
- A sensitivity report compares the entered second with the next second and reports tropical/Lahiri ascendant changes, planetary longitude shifts in arcseconds, KP ascendant sub-lord changes, planetary KP sub-lord changes and any of the 12 cuspal sub-lord changes.
- A one-second timestamp resolution is a computational feature. It does **not** mean that a future event can be predicted, or its occurrence verified, to one-second accuracy.
- Nonexistent daylight-saving local times are rejected. Ambiguous DST wall times accept fold=0 or fold=1.

## API
- GET /comparative/methods — authenticated method catalogue.
- POST /comparative/reading — authenticated comparative report.
- Both endpoints require a customer bearer session.
- Birth data is not saved to the database by this feature. Do not add birth data to request logs or analytics.

Example request body:

~~~json
{
  "full_name": "Example Person",
  "birth_date": "1990-01-01",
  "birth_time": "12:34:56",
  "timezone": "Asia/Kolkata",
  "latitude": 22.5726,
  "longitude": 88.3639,
  "target_year": 2026,
  "palmistry": {
    "hand_shape": "air",
    "finger_length": "long",
    "thumb_style": "balanced",
    "mounts": {"Jupiter": "prominent"},
    "lines": {"heart": "clear", "head": "straight", "life": "deep", "fate": "faint"}
  }
}
~~~

## Calculation engine and licensing gate
The server uses the Swiss Ephemeris Python binding with the built-in Moshier analytical ephemeris. Swiss Ephemeris is dual-licensed under AGPL or a Swiss Ephemeris Professional License. Before distributing a closed-source commercial app or activating a public service, the project owner must choose and comply with one license route. Under AGPL, the whole project must be AGPL-compatible; a proprietary commercial product generally needs the Professional License and signed contract. See the [official Swiss Ephemeris licensing terms](https://www.astro.com/swisseph/swephinfo_e.htm).

## Interpretation limits
These methods are presented as cultural and spiritual traditions. Astrology, numerology and palmistry are not scientifically validated methods for determining personality, health, relationships, financial outcomes or future events. Cross-method theme counts are descriptive comparisons, not probabilities, confidence scores or guarantees.
