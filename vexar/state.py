from __future__ import annotations

import asyncio
from collections import Counter

pipeline_lock = asyncio.Lock()
runtime_stats = Counter()
