# Roadmap

v1 (done): the gallery (source and type filters, timeline scrubber, lightbox with context),
the Messenger viewer, global search, exact-duplicate detection and the combined archive.

## Not built: ask the user before starting any of these

These came up while scoping v1 and were deliberately left out:

- A timeline or posts feed: posts, check-ins and life events in date order.
- Memories / "on this day".
- A map view of geotagged photos and check-ins.
- People pages: messages and tagged photos per friend, plus friends-list history.
- Stats, and the data FB inferred about the user (ad interests, off-Facebook activity).
- Near-duplicate photos (perceptual hashing).
- Record-level dedupe of messages across overlapping re-exports. Today only identical
  *files* are merged, and the newest container wins for each path.
- An output layout reorganized by date, for example for importing into Immich or Google
  Photos.
- Support for HTML-format exports.
- Several separate libraries or profiles in one running app.

## Known limitations

- If both an older export and a re-export are present and their `message_N.json` files sit
  at different paths, messages from both are shown. Files at identical paths resolve to the
  newest container.
- HEIC photos get no thumbnail, because Pillow can't decode them without a plugin.
- Making a thumbnail for a video in a compressed zip entry means reading the whole entry.
  Stored entries are read in place.
