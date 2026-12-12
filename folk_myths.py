"""Curated starter collection of Indian folk narratives, regional myths and beliefs.

Entries are presented as cultural folklore, oral tradition or living practice;
they are not claims that supernatural events are factual or universal.
"""

GENRES = (
    "Sacred & Divine Legends",
    "Love, Heroism & Epic Tales",
    "Spirits & Supernatural Lore",
    "Nature, Origins & Sacred Places",
    "Festivals, Rituals & Beliefs",
)

STORIES = (
    {"id":"bonbibi","title":"Bonbibi and the Forest of the Sundarbans","region":"Bengal · Sundarbans","genre":"Sacred & Divine Legends","description":"A shared forest tradition tells of Bonbibi protecting people who enter the mangroves, reminding them to respect the fragile forest and its limits."},
    {"id":"manasa","title":"Manasa Devi and the Serpent Kingdom","region":"Bengal and eastern India","genre":"Sacred & Divine Legends","description":"The Manasa tradition links serpent protection, devotion and family fortunes through stories of a goddess seeking recognition."},
    {"id":"ayyannar","title":"Ayyanar, Guardian of the Village","region":"Tamil Nadu","genre":"Sacred & Divine Legends","description":"Village shrines and guardian-horse imagery celebrate Ayyanar as a protector watching over community boundaries and fields."},
    {"id":"khandoba","title":"Khandoba of Jejuri","region":"Maharashtra","genre":"Sacred & Divine Legends","description":"Regional stories honour Khandoba as a form of Shiva and describe the lively pilgrimage traditions centred on Jejuri."},
    {"id":"jagannath","title":"Jagannath and the Renewal of the Sacred Forms","region":"Odisha · Puri","genre":"Sacred & Divine Legends","description":"The Nabakalebara tradition recounts the ceremonial renewal of Jagannath, Balabhadra and Subhadra's wooden forms."},
    {"id":"behula","title":"Behula and Lakhindar","region":"Bengal and Assam","genre":"Love, Heroism & Epic Tales","description":"In the Manasa Mangal cycle, Behula's determined journey becomes a story of love, courage and negotiation with the divine."},
    {"id":"tejimola","title":"Tejimola: The Girl Who Returned","region":"Assam","genre":"Love, Heroism & Epic Tales","description":"This Assamese folktale follows Tejimola through jealousy, loss and transformation, with nature carrying the memory of her story."},
    {"id":"pabuji","title":"Pabuji and the Sacred Camel","region":"Rajasthan","genre":"Love, Heroism & Epic Tales","description":"Songs and painted scroll performances remember Pabuji as a folk hero associated with protection, vows and the care of camels."},
    {"id":"dholamaru","title":"Dhola and Maru","region":"Rajasthan","genre":"Love, Heroism & Epic Tales","description":"A celebrated desert romance follows two lovers through separation, longing and a difficult journey toward reunion."},
    {"id":"heer","title":"Heer and Ranjha","region":"Punjab","genre":"Love, Heroism & Epic Tales","description":"Warıs Shah's celebrated version turns a tragic love story into a lasting reflection on social convention, devotion and longing."},
    {"id":"uthlen","title":"U Thlen: The Cave Serpent","region":"Meghalaya · Khasi traditions","genre":"Spirits & Supernatural Lore","description":"A cautionary Khasi legend about a dangerous serpent-like being is often told as a warning against greed and harm to the community."},
    {"id":"yakshi","title":"The Yakshi Beneath the Tree","region":"Kerala","genre":"Spirits & Supernatural Lore","description":"Kerala's varied Yakshi tales place a mysterious female spirit near trees or lonely paths, blending beauty, danger and moral caution."},
    {"id":"vetala","title":"The Vetala and the King","region":"Pan-Indian story cycles","genre":"Spirits & Supernatural Lore","description":"In the Vetala tales, a king carries a spirit that poses moral riddles, testing judgement, honesty and the meaning of duty."},
    {"id":"shakchunni","title":"Shakchunni: The Married Woman's Spirit","region":"Bengal","genre":"Spirits & Supernatural Lore","description":"Bengali folk belief describes a spirit associated with the symbols of a married woman; versions vary between districts and storytellers."},
    {"id":"naleba","title":"Nale Ba: The Night Visitor","region":"Karnataka · urban folklore","genre":"Spirits & Supernatural Lore","description":"A modern regional legend tells of a mysterious visitor said to knock at doors at night, reflecting fears and community storytelling."},
    {"id":"kanchenjunga","title":"The Sacred Presence of Kanchenjunga","region":"Sikkim and Himalayan communities","genre":"Nature, Origins & Sacred Places","description":"For many Himalayan communities, the mountain is revered as a powerful sacred presence, approached through stories, offerings and respect."},
    {"id":"amarnath","title":"The Cave of Amarnath","region":"Kashmir Himalaya","genre":"Nature, Origins & Sacred Places","description":"A pilgrimage legend connects the mountain cave with Shiva's revelation of a sacred secret; the site remains deeply significant to devotees."},
    {"id":"narmada","title":"The River Narmada's Sacred Journey","region":"Madhya Pradesh and western India","genre":"Nature, Origins & Sacred Places","description":"Regional traditions personify the Narmada as a sacred river whose banks, stones and pilgrimage route carry stories of purification."},
    {"id":"loktak","title":"Loktak Lake and the Floating Islands","region":"Manipur","genre":"Nature, Origins & Sacred Places","description":"Stories around Loktak's floating phumdis reflect the lake's special place in local life, ecology and the imagination of Manipur."},
    {"id":"arunachal","title":"The Sun and Moon in Nyishi Tradition","region":"Arunachal Pradesh","genre":"Nature, Origins & Sacred Places","description":"Nyishi oral traditions include Abo-Tani narratives and accounts of the sun and moon that connect human life with the natural world."},
    {"id":"chhath","title":"Chhath: Gratitude to the Setting and Rising Sun","region":"Bihar, Jharkhand and eastern Uttar Pradesh","genre":"Festivals, Rituals & Beliefs","description":"Families gather at rivers and ponds to offer arghya to the setting and rising sun, expressing gratitude, discipline and renewal."},
    {"id":"theyyam","title":"Theyyam: When the Deity is Embodied","region":"North Kerala","genre":"Festivals, Rituals & Beliefs","description":"A powerful ritual performance tradition combines costume, music and community worship; each theyyam has its own local history."},
    {"id":"bhootakola","title":"Bhoota Kola and the Spirit Oracle","region":"Coastal Karnataka · Tulu Nadu","genre":"Festivals, Rituals & Beliefs","description":"In a living ritual tradition, performers embody local spirits and deities while communities seek counsel, justice and protection."},
    {"id":"bonalu","title":"Bonalu and the Mother Goddess","region":"Telangana · Hyderabad","genre":"Festivals, Rituals & Beliefs","description":"The festival honours Mahakali through decorated offerings, processions and neighbourhood celebrations rooted in local devotion."},
    {"id":"bihu","title":"Bohag Bihu and the New Year","region":"Assam","genre":"Festivals, Rituals & Beliefs","description":"Springtime Bihu welcomes the Assamese new year with music, dance, food and customs celebrating renewal and the agricultural cycle."},
)


def genres():
    """Return the ordered genre names used by the explorer."""
    return GENRES


def list_stories(genre=None, page=1, page_size=5):
    """Return a stable page of stories, filtered by an optional genre."""
    try:
        page = max(1, int(page))
        page_size = max(1, min(20, int(page_size)))
    except (TypeError, ValueError):
        page, page_size = 1, 5
    rows = [item for item in STORIES if not genre or item["genre"] == genre]
    total = len(rows)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    return {
        "stories": rows[start:start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "genre": genre or "All genres",
    }


def search_stories(query="", region="", state="", genre=None, page=1, page_size=5):
    """Search the offline starter collection with region/state and genre filters."""
    rows = [item for item in STORIES if not genre or item["genre"] == genre]
    q = str(query or "").strip().casefold()
    region_q = str(region or "").strip().casefold()
    state_q = str(state or "").strip().casefold()
    rows = [
        item for item in rows
        if (not q or q in " ".join((item["title"], item["region"], item["description"])).casefold())
        and (not region_q or region_q in item["region"].casefold())
        and (not state_q or state_q in item["region"].casefold())
    ]
    try:
        page = max(1, int(page))
        page_size = max(1, min(20, int(page_size)))
    except (TypeError, ValueError):
        page, page_size = 1, 5
    pages = max(1, (len(rows) + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    return {"stories": rows[start:start + page_size], "total": len(rows),
            "page": page, "page_size": page_size, "pages": pages,
            "genre": genre or "All genres"}
