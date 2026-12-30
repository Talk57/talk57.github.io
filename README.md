# Family TV playlist

Free, ad-supported and station-run channels for IPTV Smarters or any M3U player.

- Full list: `https://talk57.github.io/tv.m3u`
- Boston only: `https://talk57.github.io/boston.m3u`
- TV guide (EPG): `https://talk57.github.io/epg.xml`

Every morning a GitHub Action checks each channel, replaces addresses that stopped working, rebuilds the TV guide for the next two days, and updates `status.md`.

To add, remove or reorder channels, edit `channels.txt`. The list rebuilds on its own a few minutes later.

Channel addresses come from the stations' own sites and from [iptv-org](https://github.com/iptv-org/iptv). Only free services are included, not re-streamed cable channels.

Guide listings come from [i.mjh.nz](https://github.com/matthuisman/i.mjh.nz).
