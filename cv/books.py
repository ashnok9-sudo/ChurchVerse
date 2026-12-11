"""The 66 books in FreeShow order (1 = Genesis) plus spoken / misheard aliases."""
NAMES = ("Genesis,Exodus,Leviticus,Numbers,Deuteronomy,Joshua,Judges,Ruth,1 Samuel,2 Samuel,1 Kings,2 Kings,"
         "1 Chronicles,2 Chronicles,Ezra,Nehemiah,Esther,Job,Psalms,Proverbs,Ecclesiastes,Song of Solomon,Isaiah,"
         "Jeremiah,Lamentations,Ezekiel,Daniel,Hosea,Joel,Amos,Obadiah,Jonah,Micah,Nahum,Habakkuk,Zephaniah,Haggai,"
         "Zechariah,Malachi,Matthew,Mark,Luke,John,Acts,Romans,1 Corinthians,2 Corinthians,Galatians,Ephesians,"
         "Philippians,Colossians,1 Thessalonians,2 Thessalonians,1 Timothy,2 Timothy,Titus,Philemon,Hebrews,James,"
         "1 Peter,2 Peter,1 John,2 John,3 John,Jude,Revelation").split(",")

_EXTRA = {
    1: "gen", 2: "exod", 3: "lev", 5: "deut,deuteronomy,duteronomy", 6: "josh", 8: "", 15: "", 16: "neh",
    19: "psalm,psalms,psa,salm,salms", 20: "proverb,prov", 21: "eccl,ecclesiastics",
    22: "song of songs,songs of solomon", 23: "isa,isiah", 24: "jer", 26: "ezek", 30: "", 35: "habbakuk,habakuk",
    40: "matt,mathew", 44: "acts of the apostles", 45: "roman,rom", 48: "galations", 49: "ephesian",
    50: "philippian,filipians,phillipians", 51: "colossian,collosians", 58: "hebrew,heb", 59: "",
    66: "revelations,rev",
}

# What speech recognition tends to write for hard-to-hear books and accents.
_MISHEARD = {
    2: "exodis,exodas,exodes,exodos,exidus,exedus,exodous,exudus,oxidus,exit us,ex odus,ex o dus,x o dus,exo dus,"
       "ex of us,x of us,ex a dus,exodus's,exo this",
    3: "levitikus,leviticas,levitacus,lev it a cus,levitical,levitic us,leviticus's",
    5: "deuteronomi,deuteronomee,deut ronomy,due teronomy,duty ronomy,deuter nomy,dueteronomy,deuteronomy's",
    6: "joshuah,joshua's", 16: "nehemia,neh emiah,nehamiah,nehemiyah",
    21: "ecclesiasties,eclesiastes,ecclesiaste,ecclesiastis,eccles", 24: "jeremia,jeramiah",
    25: "lamentation", 26: "ezekial,ezekeil,ezeekiel,ezekiel's", 28: "hosia,hoshea",
    31: "obadia,obediah,obadyah", 33: "mica,mika", 34: "nahoom,naum", 35: "habakuk,habacuc",
    36: "zephania,sephaniah,zefaniah,zeph", 37: "hagai,haggi,hagi,haggia",
    38: "zachariah,zecharia,zacharia,zekariah", 39: "malaki,malachy,malakai", 57: "philemen,filemon,phylemon",
}

# Everyday English words: a bare "<word> 5" is not enough to count as a reference.
AMBIGUOUS = {4, 7, 18, 41, 44}  # Numbers, Judges, Job, Mark, Acts


def _aliases():
    out = {}
    for i, name in enumerate(NAMES, 1):
        low = name.lower()
        out[low] = i
        for extra in filter(None, f"{_EXTRA.get(i, )},{_MISHEARD.get(i, )}".split(",")):
            out[extra] = i
        if low[0] in "123":  # "1 cor", "1 corinthian"
            rest = low[2:]
            for short in {rest.rstrip("s"), rest[:3], rest[:4]}:
                out.setdefault(f"{low[0]} {short}", i)
    return out


ALIASES = _aliases()


def add_alias(phrase, book):
    """Teach the app a spelling it keeps getting wrong. -> the stored key, or None if unusable."""
    import re
    key = " ".join(re.findall(r"[a-z0-9']+", phrase.lower()))
    if not 1 <= book <= 66 or not 1 <= len(key.split()) <= 5 or not re.search(r"[a-z]{3}", key):
        return None
    ALIASES[key] = book
    return key
