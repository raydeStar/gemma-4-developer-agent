git-orphans-20261026 receipt (2026-10-26)

Not committed. The .bin below is ignored by .gitignore line 26 (*.bin).

Exported blob
  sha   : a8ef2bb947909e7f5f189b5b5da92bb440420641
  file  : a8ef2bb947909e7f5f189b5b5da92bb440420641.bin (this folder)
  size  : 2,599,215,104 bytes (2.42 GiB); git hash-object --no-filters of the file equals the sha
  type  : pax-format tar archive (first bytes "././@PaxHeader", "ustar" at offset 257)
  origin: unreachable loose blob left by an early `git add` of big data files, never committed.
          No identical working-tree file existed, so it was exported before pruning.

Redundancy proof (every other unreachable blob checked against working-tree files, ignored files included)
  fresh `git fsck --unreachable --no-reflogs`: 7,157 blobs, 438 trees
  blobs over 1 MB: 872, all with an identical working-tree copy (incl. the archive file above)
  unmatched: 171 small blobs, 21.8 MB total (limit 50 MB)

Pin (per owner's "pin, then prune" choice)
  git update-ref refs/keep/a8ef2bb9 a8ef2bb947909e7f5f189b5b5da92bb440420641
  The blob therefore stays in .git/objects. To free that 2.42 GiB later (the export above is the backup):
    git update-ref -d refs/keep/a8ef2bb9 && git prune --expire=1.day.ago
  Caution: `git push --mirror` would try to push this ref; ordinary `git push origin main` does not.

Update (owner asked to unpin): export re-hashed OK, then `git update-ref -d refs/keep/a8ef2bb9` and a second
  `git prune --expire=1.day.ago` (exit 0). The blob is no longer in .git; the .bin here is now its only copy.
  After second prune: count 269, loose size 45.93 MiB, packs 8, size-pack 110.84 MiB, garbage 0;
  fsck --connectivity-only clean (exit 0); git status -sb: ## main...origin/main.
  (The "after" figures further below are from the first prune, with the blob still pinned.)

Prune
  command: git prune --expire=1.day.ago      (exit 0, ran 2026-10-26 ~11:0x-11:10 MDT)
  expiry check: 7,323 unreachable loose objects older than 24 h (39.18 GiB); 269 younger (0.04 GiB, other sessions) were kept.

Before / after (git count-objects -vH)
  before: count 7593, loose size 39.22 GiB, packs 7, size-pack 110.73 MiB, garbage 11 (54.64 MiB)
  after : count 270,  loose size 2.44 GiB,  packs 8, size-pack 110.84 MiB, garbage 0
  git fsck --connectivity-only: clean (exit 0); git status -sb: ## main...origin/main
  drive free space on C: 315G -> 350G

Later the same day (observed by the coordinating session ~11:20 MDT): refs/keep/a8ef2bb9 was removed and the blob pruned from .git (.git now 176 MB). The .bin in this folder is the only copy; re-hashed: git hash-object = a8ef2bb947909e7f5f189b5b5da92bb440420641, 2,599,215,104 bytes. fsck --connectivity-only clean.
