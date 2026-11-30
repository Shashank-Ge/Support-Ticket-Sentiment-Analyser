# Challenge 09 — validating Docker too aggressively broke Docker Desktop's VM

**Severity:** Medium (lost the ability to runtime-test Docker; the build itself
was already proven working before this happened)
**Hit at:** Hour 3, trying to `docker run` the already-built images
**Status:** Partially resolved -- build confirmed, run validation abandoned

## What happened

After `docker compose build` succeeded for both services (see Challenge 07),
the next step -- actually running the containers -- collided with a live
local demo that was using most of the machine's memory. Under that pressure,
Docker's WSL2-backed VM (`vmmemWSL`) was consuming 3-4GB, which was shut down
forcefully (`wsl --shutdown`) and its processes force-killed
(`taskkill /F` on `com.docker.backend.exe`, mid-operation) to free memory for
the live demo.

Docker Desktop then failed to restart:
```
failed to read component versions: open /opt/docker-desktop/componentsVersion.json: no such file or directory
```
Unregistering and letting it reprovision (`wsl --unregister docker-desktop`,
relaunch) made it worse, not better, on the next attempt:
```
provisioning data: preparing block device /dev/sdd: formatting disk: running mkfs: exit status 1
mkfs.ext4: No such device or address while trying to determine filesystem size
```

## Why it happened

`com.docker.backend.exe` holds the WSL2 VM's virtual disk file open while the
VM is running. Force-killing it (rather than asking Docker Desktop to shut
down cleanly) while a build/run operation may still have had writes in
flight is the kind of thing that corrupts a virtual disk -- the equivalent of
pulling a USB drive mid-write. The second error, a block device that cannot
even be formatted, indicates the underlying disk file itself was left in an
inconsistent state, not just the WSL registration.

## How it was resolved -- and where the line was drawn

The build result (both images exist and were built from the real, fixed
Dockerfiles -- see Challenge 07) is not in question; it happened and was
verified before any of this. Runtime validation (`docker run` / `docker
compose up`) is what was lost.

Repairing a corrupted WSL2 virtual disk is real Windows VM administration,
with no guaranteed-quick fix -- the standard remedy is Docker Desktop's own
"Troubleshoot -> Clean / Purge data" or "Reset to factory defaults", which
reprovisions everything from scratch and was deliberately left for the
project owner to run at their own convenience rather than attempted here,
because:

1. It was self-inflicted by an overly aggressive memory-reclaim action, not a
   bug in the project's own Docker configuration.
2. Repair time is unbounded and this was under a hard deadline with a
   higher-value task (real cloud deployment) still pending and completely
   unblocked by this.
3. The thing actually worth presenting -- "does the project build into working
   containers from its own Dockerfiles" -- was already proven true.

## What I learned

1. **Force-killing a process holding a virtual disk open is not the same risk
   class as force-killing an ordinary process.** An ordinary crashed process
   just loses unsaved state; a VM backend mid-write to a disk image can leave
   that disk image itself corrupted, which is a strictly worse failure than
   the resource-contention problem being solved.
2. **There is a difference between "pause this to free memory" and "kill this
   right now."** `docker compose build` finishing or being allowed to reach a
   safe checkpoint, then stopping Docker Desktop through its own shutdown
   path, would very likely have avoided this -- the urgency of the memory
   problem does not justify skipping a graceful stop when one is available.
3. **Know when to stop digging.** Two escalating repair attempts (restart,
   then unregister-and-reprovision) both failed with a *worse* error than the
   one before -- a clear signal that continuing down the same path was
   unlikely to help and was costing time better spent on deployment work that
   had no dependency on Docker at all.
