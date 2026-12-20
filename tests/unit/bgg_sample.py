"""Made-up BGG answers in the shape of BGG's XML API 2, for tests. No test talks to the real BGG."""

CASTLE_BGG_ID = 900001
TOWER_BGG_ID = 900002

SEARCH = """<?xml version="1.0" encoding="utf-8"?>
<items total="3" termsofuse="https://boardgamegeek.com/xmlapi/termsofuse">
  <item type="boardgame" id="900001">
    <name type="primary" value="Castle Builders"/>
    <yearpublished value="2001"/>
  </item>
  <item type="boardgame" id="900002">
    <name type="alternate" value="Burgbauer: Der Turm"/>
    <yearpublished value="2003"/>
  </item>
  <item type="boardgameexpansion" id="900002">
    <name type="primary" value="Castle Builders: The Tower"/>
    <yearpublished value="2003"/>
  </item>
  <item type="boardgame" id="900001">
    <name type="alternate" value="Burgbauer"/>
    <yearpublished value="2001"/>
  </item>
</items>"""

EMPTY_SEARCH = """<?xml version="1.0" encoding="utf-8"?>
<items total="0" termsofuse="https://boardgamegeek.com/xmlapi/termsofuse"></items>"""


def numplayers(count, best, recommended, not_recommended):
    return (
        f'<results numplayers="{count}">'
        f'<result value="Best" numvotes="{best}"/>'
        f'<result value="Recommended" numvotes="{recommended}"/>'
        f'<result value="Not Recommended" numvotes="{not_recommended}"/>'
        "</results>"
    )


# BGG escapes its descriptions twice: "&amp;quot;" in the XML for a quotation mark. The hidden
# run after "Build" is dropped when it is read (D116)
DESCRIPTION = (
    "Build\ufe0d\ufe02\ufe0f a castle together.&#10;&#10;"
    "Players take turns &amp;amp; &amp;quot;stack&amp;quot; walls."
)


def thing(
    image="https://cf.geekdo-images.com/castle/pic1.jpg",
    thumbnail="https://cf.geekdo-images.com/castle/thumb.jpg",
):
    image_element = f"<image>{image}</image>" if image else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<items termsofuse="https://boardgamegeek.com/xmlapi/termsofuse">
  <item type="boardgame" id="900001">
    <thumbnail>{thumbnail}</thumbnail>
    {image_element}
    <name type="primary" sortindex="1" value="Castle Builders"/>
    <name type="alternate" sortindex="1" value="Burgbauer"/>
    <description>{DESCRIPTION}</description>
    <yearpublished value="2001"/>
    <minplayers value="2"/>
    <maxplayers value="5"/>
    <poll name="suggested_numplayers" title="User Suggested Number of Players" totalvotes="120">
      {numplayers(1, 0, 2, 40)}
      {numplayers(2, 10, 50, 20)}
      {numplayers(3, 60, 30, 5)}
      {numplayers(4, 50, 40, 5)}
      {numplayers(5, 5, 30, 40)}
      {numplayers("5+", 0, 0, 30)}
    </poll>
    <poll-summary name="suggested_numplayers" title="User Suggested Number of Players">
      <result name="bestwith" value="Best with 3&#8211;4 players"/>
    </poll-summary>
    <playingtime value="90"/>
    <minplaytime value="45"/>
    <maxplaytime value="90"/>
    <minage value="10"/>
    <poll name="language_dependence" title="Language Dependence" totalvotes="30">
      <results>
        <result level="21" value="No necessary in-game text" numvotes="2"/>
        <result level="22" value="Some necessary text" numvotes="20"/>
        <result level="23" value="Moderate in-game text" numvotes="8"/>
        <result level="24" value="Extensive use of text" numvotes="0"/>
        <result level="25" value="Unplayable in another language" numvotes="0"/>
      </results>
    </poll>
    <link type="boardgamecategory" id="1035" value="Medieval"/>
    <link type="boardgamemechanic" id="2072" value="Dice Rolling"/>
    <link type="boardgamemechanic" id="9999" value="Castle Stacking"/>
    <link type="boardgameexpansion" id="900002" value="Castle Builders: The Tower"/>
    <statistics page="1">
      <ratings>
        <usersrated value="500"/>
        <average value="7.1"/>
        <averageweight value="2.2667"/>
        <numweights value="45"/>
      </ratings>
    </statistics>
  </item>
</items>"""


TOWER_THING = """<?xml version="1.0" encoding="utf-8"?>
<items termsofuse="https://boardgamegeek.com/xmlapi/termsofuse">
  <item type="boardgameexpansion" id="900002">
    <name type="primary" sortindex="1" value="Castle Builders: The Tower"/>
    <description></description>
    <yearpublished value="2003"/>
    <minplayers value="2"/>
    <maxplayers value="5"/>
    <minplaytime value="0"/>
    <maxplaytime value="0"/>
    <minage value="0"/>
    <link type="boardgameexpansion" id="900001" value="Castle Builders" inbound="true"/>
    <statistics page="1">
      <ratings><averageweight value="0"/><numweights value="0"/></ratings>
    </statistics>
  </item>
</items>"""


def cover_jpeg():
    """A cover as BGG's picture server would send it: 300 × 400 pixels, dark red."""
    import io

    from PIL import Image

    data = io.BytesIO()
    Image.new("RGB", (300, 400), (120, 20, 20)).save(data, "JPEG")
    return data.getvalue()
