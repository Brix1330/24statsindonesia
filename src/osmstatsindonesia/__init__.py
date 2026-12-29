"""24 jam OSM Indonesia — paket pengolah data statistik OpenStreetMap.

ROOT = akar repo (3 tingkat ke atas dari src/osmstatsindonesia/), didefinisikan
sekali di sini.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
