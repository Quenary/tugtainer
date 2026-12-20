# CHANGELOG


## v2.1.2 (2026-12-20)

### Bug Fixes

- Ignore retained health of non-running containers
  ([`75e58a6`](https://github.com/Quenary/tugtainer/commit/75e58a6dcc8179f0665931a2d4a41e3a573f243d))

- Resolve repository tag when Config.Image is an image ID
  ([`8f71709`](https://github.com/Quenary/tugtainer/commit/8f7170997efb6faecad5cbddeae898e2359293ae))

- Show validation error for invalid password on setup
  ([`342061a`](https://github.com/Quenary/tugtainer/commit/342061a0bd00491435a86137df051a05967b9f40))


## v2.1.1 (2026-12-03)

### Bug Fixes

- Handle exposed ports correctly based on network mode during container recreation
  ([`9b1543e`](https://github.com/Quenary/tugtainer/commit/9b1543e74eac81465dc4d29c53e5d608f4627078))

- Keep device requests when recreating a container
  ([`22d3af0`](https://github.com/Quenary/tugtainer/commit/22d3af09a25ab9f491d87177c0f13713784e2432))

- Recreate dependents that share a replaced container namespace
  ([`a699f87`](https://github.com/Quenary/tugtainer/commit/a699f871db13953b1e036937fc59e6954dbb9bb6))

- **backend**: Authenticate metadata fetch after an anonymous 429
  ([`7381860`](https://github.com/Quenary/tugtainer/commit/73818600bf0954249d34d8bf1e6736213db03c32))

- **backend**: Mark host update failed when a container fails
  ([`a18e38d`](https://github.com/Quenary/tugtainer/commit/a18e38dca129d3b56b0decf6d217b94f4142aa79))

- **runtime**: Omit MemorySwappiness when recreating on Podman 5+
  ([`9d078a5`](https://github.com/Quenary/tugtainer/commit/9d078a51a83a962a99403523d7ba26ab770ed007))

- **runtime**: Recreate containers on Podman without changing Docker create
  ([`1dc8637`](https://github.com/Quenary/tugtainer/commit/1dc86373a440eb705f420ce207eb586d65ce38e9))

- **runtime**: Treat gateway priority 0 as unset
  ([`8ea57f6`](https://github.com/Quenary/tugtainer/commit/8ea57f694d9373f4f6513998904b20e0c94fd354))


## v2.1.0 (2026-11-20)

### Bug Fixes

- Add job id and stop tracking jobs by history index
  ([`05030b3`](https://github.com/Quenary/tugtainer/commit/05030b369dad73b73ac9fce96cda9ac9ddb6e7e9))

- **backend**: Cap per-host completed job history
  ([`3f73786`](https://github.com/Quenary/tugtainer/commit/3f737865f0e27aca6c2b519f77f9c5c1d4f77e61))

- **backend**: Keep stdin_open when recreating a container
  ([`4a0590d`](https://github.com/Quenary/tugtainer/commit/4a0590de9b0bf2b131565f6dc688f80f0d530680))

### Features

- Docker 24 (api 1.43) support
  ([`be5480f`](https://github.com/Quenary/tugtainer/commit/be5480f2533f71bbfc905fed875df6a7e3b13d37))


## v2.0.0 (2026-11-10)

### Build System

- Build multi-arch images natively and drop linux/arm/v7
  ([`f5999aa`](https://github.com/Quenary/tugtainer/commit/f5999aa0ab4b4312e8625009eaf018192b0340b1))

### Breaking Changes

- Published images no longer include linux/arm/v7. 2.x images are linux/amd64 and linux/arm64 only.


## v1.45.3 (2026-11-10)

### Bug Fixes

- **security**: Require verified email for OIDC email allowlist
  ([`f190b67`](https://github.com/Quenary/tugtainer/commit/f190b67f9b6cdd8b8056d5463e848564957b1c3d))

- **swarm**: Don't report a no-op service update as updated
  ([`de7ee37`](https://github.com/Quenary/tugtainer/commit/de7ee37f35e71e36d8f26363623a7d71bf8a2347))

- **swarm**: Exclude service task containers from container check and update
  ([`e8a3f2d`](https://github.com/Quenary/tugtainer/commit/e8a3f2dfbbf3a02fc3cab297c75db8d988e8e0ee))

- **swarm**: Report the error when a service update fails
  ([`73d19ce`](https://github.com/Quenary/tugtainer/commit/73d19ce214efde65c9018d9c19018781b9b3e1a4))

### Features

- Replace python-on-whales with async Docker/Podman Engine API client
  ([#271](https://github.com/Quenary/tugtainer/pull/271),
  [`1481464`](https://github.com/Quenary/tugtainer/commit/14814643b8728fcb96d52ccbb2d371b532122747))

- **swarm**: Include services in scheduled and global check/update
  ([`83bf753`](https://github.com/Quenary/tugtainer/commit/83bf7530cfa88bf58793f6ef65eb93dbcff82aa4))


## v1.45.2 (2026-11-08)

### Bug Fixes

- **frontend**: Reload services after a job only on swarm hosts
  ([`38a30a2`](https://github.com/Quenary/tugtainer/commit/38a30a21378368e162c24060d4790d1349f347f8))


## v1.45.1 (2026-10-30)

### Bug Fixes

- **security**: Backend/agent dependencies audit, replace python-jose to PyJWT
  ([`f0414de`](https://github.com/Quenary/tugtainer/commit/f0414dee20fc0f2c6e3df5a9682d98bd58206095))

### Documentation

- Align guidelines and feature docs with the code, consistant doc styles
  ([`f84fafa`](https://github.com/Quenary/tugtainer/commit/f84fafa9a5e0b8b71181fccbc2bf0e482e45467e))


## v1.45.0 (2026-10-27)

### Features

- Add opt-in self-update of the app container
  ([#267](https://github.com/Quenary/tugtainer/pull/267),
  [`c1fc50e`](https://github.com/Quenary/tugtainer/commit/c1fc50ecd0c2def57e240bccd22ac71609670292))


## v1.44.3 (2026-10-24)

### Bug Fixes

- **backend**: Drop old image-defined envs/labels, keep overrides
  ([`833595c`](https://github.com/Quenary/tugtainer/commit/833595c67b7357bd6c701febc4128513cc7fb9d6))


## v1.44.2 (2026-10-24)

### Bug Fixes

- **backend**: Keep -v binds in HostConfig.Binds on container recreation
  ([`4fd3654`](https://github.com/Quenary/tugtainer/commit/4fd3654a8252e6f2cec22e5674292b79655f13e5))

### Documentation

- **backend**: Drop the example from the binds docstring
  ([`c0d01dd`](https://github.com/Quenary/tugtainer/commit/c0d01dd6827e92fe6c856b7344f7990e306e4362))


## v1.44.1 (2026-10-05)

### Bug Fixes

- **frontend**: App loading with locale-only languages
  ([`dd78d49`](https://github.com/Quenary/tugtainer/commit/dd78d4952aa566269bf25cb19722b995d4a8cd40))


## v1.44.0 (2026-10-01)

### Bug Fixes

- Preserve --init and --pid on update
  ([`8f1d5cd`](https://github.com/Quenary/tugtainer/commit/8f1d5cd8941f83ee8ea83262257270ce778db965))

### Documentation

- Migrate from primeng adr
  ([`b7a68ee`](https://github.com/Quenary/tugtainer/commit/b7a68ee0c58c122ac597eb3a641b223559ab52d6))

### Features

- Hide container with `dev.quenary.tugtainer.hidden` label
  ([`6ead27a`](https://github.com/Quenary/tugtainer/commit/6ead27a936b2e8a569c7e4945dd753f4c261dc00))

- Show the version of a pending digest update
  ([`bc3e0c7`](https://github.com/Quenary/tugtainer/commit/bc3e0c77a6709576b7fefaa86bcd33d27dd3b21a))

- Sync AGENT_SECRET for local agent, log warning on missing AGENT_SECRET
  ([`af3507c`](https://github.com/Quenary/tugtainer/commit/af3507cd38cfb4e9a52c46900c1876981001b36d))

- **security**: Initial password setup with one-time code
  ([`9516129`](https://github.com/Quenary/tugtainer/commit/9516129b1c5db7febd668dbf93d0b6e9e71d55e0))


## v1.43.0 (2026-09-25)


## v1.42.0 (2026-09-24)

### Bug Fixes

- **backend**: Manual `update all` updates all available containers
  ([`5e60f86`](https://github.com/Quenary/tugtainer/commit/5e60f86e30f68746c249238d6de4dc4b8d86ade3))

### Documentation

- Move documentation sections from README to dedicated files
  ([`b64567f`](https://github.com/Quenary/tugtainer/commit/b64567f7e23b63de0f0b1cb1e89ff9aab9ceb39c))

### Features

- Auto_check and auto_update custom labels
  ([`b066106`](https://github.com/Quenary/tugtainer/commit/b0661066ccdf05a1abe78714b3e152880f8ac0a2))

- Batch container commands
  ([`28ab8b0`](https://github.com/Quenary/tugtainer/commit/28ab8b092915f5736c5ba4ac624f0df033f7b9ec))

- Swarm support
  ([`3ab7cbf`](https://github.com/Quenary/tugtainer/commit/3ab7cbffc8f191b9183ec57947792f53b2b79b34))


## v1.41.0 (2026-09-12)

### Bug Fixes

- **backend**: Check all cron jobs in self health check endpoint
  ([`2a043b2`](https://github.com/Quenary/tugtainer/commit/2a043b2dc696148024422efad921f767bff07d9c))

- **backend**: Clear update_available flag for removed containers
  ([`b4d7722`](https://github.com/Quenary/tugtainer/commit/b4d77220b30e892129b7f61c8b6304fd1b357297))

- **backend**: Validate HEALTH_MONITOR_CRON_EXPR setting before save
  ([`cf49d83`](https://github.com/Quenary/tugtainer/commit/cf49d8371c5a7cf8c526c9fe05556285ae52228d))

### Documentation

- Add AGENTS.md with architecture overview and development guidelines
  ([`a5b76bc`](https://github.com/Quenary/tugtainer/commit/a5b76bc4b801b6541078bf9d2bda49238f86d1ea))

### Features

- Add container health monitoring and history tracking
  ([`ed88106`](https://github.com/Quenary/tugtainer/commit/ed881065f6c63b0d87524855912f12c0c168598b))

- Validate all cron jobs in health endpoint and add tests
  ([`a50d50d`](https://github.com/Quenary/tugtainer/commit/a50d50d7e19a64acbef4bf59c2e9ee0ba391a627))


## v1.40.0 (2026-09-07)

### Bug Fixes

- **backend**: Preserve extra_hosts on update
  ([`e2dbc49`](https://github.com/Quenary/tugtainer/commit/e2dbc4992f0c0a951eb08bff4a0937aa9e213cde))

### Features

- Add per-container healthcheck timeout
  ([`1938a9c`](https://github.com/Quenary/tugtainer/commit/1938a9cd1b23d7eebc7b19b10afc6c9f87e86579))


## v1.39.0 (2026-09-06)


## v1.38.0 (2026-09-04)

### Bug Fixes

- **backend**: Return empty summary for failed host instead of req error
  ([`7768c37`](https://github.com/Quenary/tugtainer/commit/7768c378b4428f45f7466c95dcf507dca8dd7783))

### Features

- Configurable CORS
  ([`f384b6d`](https://github.com/Quenary/tugtainer/commit/f384b6d02597b2bec7732c597c4c076449e828cf))

- Display current version on container card from labels
  ([`12ee703`](https://github.com/Quenary/tugtainer/commit/12ee703c3a455e43548bbf1bccf9f446be6505e8))

- Implement real-time job progress tracking via WebSockets and refactor authentication dependency
  injection
  ([`9bd8df8`](https://github.com/Quenary/tugtainer/commit/9bd8df82eab818bc46a401d5468a8196259868b5))


## v1.37.0 (2026-09-03)

### Bug Fixes

- Prevent host form overwrite on poll of progress
  ([`6c4939b`](https://github.com/Quenary/tugtainer/commit/6c4939b08ffca30a5902e6f910dece40589f2c09))

- Side menu hosts list scroll on overflow
  ([`b2f6e56`](https://github.com/Quenary/tugtainer/commit/b2f6e56cc0988ab1a4cfd110b7af0a06efd53a62))

### Documentation

- Update socket-proxy config with newly required ALLOW_* permissions
  ([`c46ca77`](https://github.com/Quenary/tugtainer/commit/c46ca77daedbbe4de0e7f8f6aa231e0c7c26a512))

### Features

- Sanitize host URLs by stripping whitespace and update validation regex to reject invalid
  characters
  ([`b4e786d`](https://github.com/Quenary/tugtainer/commit/b4e786d827a0a693357bf7b8fe2a0842d8ec9428))


## v1.36.0 (2026-08-30)

### Features

- Add source code link to container card
  ([`413a56f`](https://github.com/Quenary/tugtainer/commit/413a56f57af12ce9afd317c27602079a3a089c31))

- Add SSL CA support for agent communication
  ([`287f6b9`](https://github.com/Quenary/tugtainer/commit/287f6b9f60035eaf66107b9767fce6b71e41b178))

- Show live job journal in the progress dialog
  ([`f8f4248`](https://github.com/Quenary/tugtainer/commit/f8f424868440e6df7fe57677a4ca3d6a1a428a02))

- Unify check/update around Job and HostState, batch check/update
  ([`c37b73f`](https://github.com/Quenary/tugtainer/commit/c37b73fac90b036a3b3391b7457bdbab9f6ea408))


## v1.35.0 (2026-08-28)

### Bug Fixes

- Inherit image healthcheck instead of flattening to CMD-SHELL
  ([`7d88a6b`](https://github.com/Quenary/tugtainer/commit/7d88a6b9c3be234a60e62a61860199f3bc5bcfd5))

- **backend**: Log missing notification URLs instead of exception
  ([`54df780`](https://github.com/Quenary/tugtainer/commit/54df780186e0b305b2587d0058b1a2d28fca199f))

### Features

- Add by_update_available_auto_check to host summary
  ([`84d5514`](https://github.com/Quenary/tugtainer/commit/84d551422197d33bd3c11a4d48bcc1f91b56e4ab))

- Add support for Docker-style VAR_FILE secrets
  ([`d1e90b5`](https://github.com/Quenary/tugtainer/commit/d1e90b5676f81570d06943c460db5f75fce24b56))

- **frontend**: Add autofocus to OIDC login button
  ([`bd887e7`](https://github.com/Quenary/tugtainer/commit/bd887e7e4e2a0ff15724ed465f503587fe22f151))

- **frontend**: Hosts dashboard styles optimized for smaller screens
  ([`aa83076`](https://github.com/Quenary/tugtainer/commit/aa83076adc4bea5788b4fce64ae35a2f37ecf00a))

- **frontend**: Scrollable toolbars/headers for smaller screens
  ([`2139698`](https://github.com/Quenary/tugtainer/commit/21396981b963e776f42e4afba991888cc8135ad7))


## v1.34.3 (2026-08-27)

### Bug Fixes

- **security**: Match registry credentials by exact host
  ([`4fb97c0`](https://github.com/Quenary/tugtainer/commit/4fb97c0eb554550be93f0652eb8fcc5d352b8bd6))


## v1.34.2 (2026-08-25)

### Bug Fixes

- Allow --link on network connect after container update
  ([`f9710b9`](https://github.com/Quenary/tugtainer/commit/f9710b99af46cb552e9c282a75491601d364e1fe))

- **security**: Canonicalize numeric IPv4 in SSRF checks
  ([`99aff9c`](https://github.com/Quenary/tugtainer/commit/99aff9c1ae20449c3531f7116b4d8851fa274417))

- **security**: Pin validated agent IPs to block DNS rebinding
  ([`9bded04`](https://github.com/Quenary/tugtainer/commit/9bded04b91bd2c0e63ee094470effdbfe3a4ed49))


## v1.34.1 (2026-08-24)

### Bug Fixes

- **security**: Restructure notifications documentation
  ([`b838239`](https://github.com/Quenary/tugtainer/commit/b8382395236c63f3b00922d3a88f54f4a409cfab))

### Documentation

- Add security policy and update references in README and NOTIFICATIONS
  ([`b838239`](https://github.com/Quenary/tugtainer/commit/b8382395236c63f3b00922d3a88f54f4a409cfab))


## v1.34.0 (2026-08-24)

### Features

- Retain previous image info after update (#230) by @Ian-Costa18
  ([`24ca811`](https://github.com/Quenary/tugtainer/commit/24ca8111a5d9ff034153cf70e3e3544fb5593606))


## v1.33.0 (2026-08-09)

### Features

- Implement update delay (global, per container)
  ([`60db3f9`](https://github.com/Quenary/tugtainer/commit/60db3f901d69f3c814a2cf694e5af79cbbf62e5e))

- **frontend**: Status filter to containers table
  ([`e6db6c8`](https://github.com/Quenary/tugtainer/commit/e6db6c82429fd4a7c15a2fcd42a8c9b8e098ee3a))


## v1.32.3 (2026-08-09)

### Bug Fixes

- **backend**: Drop labels rejected by docker CLI (spaces, tabs in keys)
  ([`c3a0359`](https://github.com/Quenary/tugtainer/commit/c3a0359b061526d1a29512fd6b76d2f120823acd))


## v1.32.2 (2026-08-08)

### Bug Fixes

- **backend**: Normalization of --uts and --userns (podman/docker cli compatibility)
  ([`19cfd42`](https://github.com/Quenary/tugtainer/commit/19cfd42b8d22a2fcebe53479ac05cbe90a149097))

- **backend**: Normalize Docker Hub aliases for remote digest checks
  ([`ca11328`](https://github.com/Quenary/tugtainer/commit/ca1132859085557cf932776995ae7bd89a11f6c4))


## v1.32.1 (2026-08-08)

### Bug Fixes

- **backend**: Preserve primary network and endpoint links on recreate
  ([`232c9c6`](https://github.com/Quenary/tugtainer/commit/232c9c6fa0f99129be224eb322c18f6ccc2990cd))


## v1.32.0 (2026-08-06)

### Bug Fixes

- **i18n**: Chinese translation update
  ([`35f145f`](https://github.com/Quenary/tugtainer/commit/35f145f288542a2a90f23a242c39d92d0a4adcd2))

- **i18n**: Update ko translation
  ([`61d0b4b`](https://github.com/Quenary/tugtainer/commit/61d0b4b6b4186946facfa7d1dd0642b4374c6b3e))

- **i18n**: Update translation keys for container card
  ([`cd89276`](https://github.com/Quenary/tugtainer/commit/cd89276c6ef370a754ff7cff281372610c1f8a57))

### Features

- **frontend**: Add Korean (ko) translation ([#213](https://github.com/Quenary/tugtainer/pull/213),
  [`921c537`](https://github.com/Quenary/tugtainer/commit/921c537444f023b4bffe76f33bd5b64c91344a9b))

- **i18n**: Lang/locale selection in menu
  ([`9b0477d`](https://github.com/Quenary/tugtainer/commit/9b0477d47e6487a5bdf5b910b43a2c33654ac9e3))

- **i18n**: Russian translation
  ([`f53a018`](https://github.com/Quenary/tugtainer/commit/f53a01879b75ba6cc1954b53242b9154c84d9cd7))


## v1.31.4 (2026-08-06)

### Bug Fixes

- **security**: Stop returning host agent secrets in API responses
  ([`003146f`](https://github.com/Quenary/tugtainer/commit/003146f280368836fbe36b71c1fb72e3c7a31214))

### Documentation

- Check and update in separate md
  ([`6ef3173`](https://github.com/Quenary/tugtainer/commit/6ef317318ee8c711b1e482d34e20b5e699036d50))

- Contributing in separate md
  ([`bddd54b`](https://github.com/Quenary/tugtainer/commit/bddd54b1562e43caffb4a1c25e14de6a78ee43d8))

- Readme typos and style
  ([`71db878`](https://github.com/Quenary/tugtainer/commit/71db8782bb8030609e22f5680d7d80215b086323))

- Rm todo list from readme
  ([`22ceb5d`](https://github.com/Quenary/tugtainer/commit/22ceb5d545251b10529ab257135afd2e2fd7db05))

- Update screenshots, separate md for screenshots
  ([`ec91efb`](https://github.com/Quenary/tugtainer/commit/ec91efb8654c31848ca6514b15f408e4cad5c8b0))

- **docker-compose**: Clarify AGENT_SECRET and network configuration options
  ([`cb2f66d`](https://github.com/Quenary/tugtainer/commit/cb2f66ddca75c35467caf3e2b202dfca8a09b2c2))


## v1.31.3 (2026-08-06)

### Bug Fixes

- **security**: Re-validate notification URLs before send
  ([`4aabbc5`](https://github.com/Quenary/tugtainer/commit/4aabbc5e98851d641de2c96aff38fcdc10b14e89))

- **security**: Verify OIDC ID tokens and add optional identity allowlist
  ([`b55269b`](https://github.com/Quenary/tugtainer/commit/b55269b6a3bfd43b0f2f5bd5f137ee0c81b7c2e4))

### Documentation

- **security**: Update README and docker-compose to clarify AGENT_SECRET requirements and usage
  ([`3eac9d7`](https://github.com/Quenary/tugtainer/commit/3eac9d739961e1bc91a2a70c7e6c04c4ca32b35e))


## v1.31.2 (2026-08-04)

### Bug Fixes

- **security**: Add agent URL validation and configuration options
  ([`69701cc`](https://github.com/Quenary/tugtainer/commit/69701cca4d7edf8577d5ea897688b524ddd24d1f))

### Documentation

- Update README with SSRF protection details for agent host URLs
  ([`69701cc`](https://github.com/Quenary/tugtainer/commit/69701cca4d7edf8577d5ea897688b524ddd24d1f))


## v1.31.1 (2026-08-01)

### Bug Fixes

- Update does not work on Podman (On Windows)
  ([#218](https://github.com/Quenary/tugtainer/pull/218),
  [`7acf8a6`](https://github.com/Quenary/tugtainer/commit/7acf8a641a46638a77e444e8dd75326b18ad84ac))


## v1.31.0 (2026-08-01)

### Features

- Container update lifecycle hooks (pre_update, post_update, pre_stop, pre_rollback, post_rollback)
  ([#217](https://github.com/Quenary/tugtainer/pull/217),
  [`f807199`](https://github.com/Quenary/tugtainer/commit/f807199255174d54b0e440c58b9c575a5fbaf50a))


## v1.30.9 (2026-07-20)

### Bug Fixes

- **backend**: Update fails due to flattened entrypoint
  ([#215](https://github.com/Quenary/tugtainer/pull/215),
  [`25689f9`](https://github.com/Quenary/tugtainer/commit/25689f98f69d08cb3d70289f029f1014c70715a3))


## v1.30.8 (2026-07-01)

### Bug Fixes

- **backend**: Double quotes for gpus arg with multiple params
  ([`14d63a0`](https://github.com/Quenary/tugtainer/commit/14d63a0e96c5cfb47be9d3ab70bbf27d50eae3bf))


## v1.30.7 (2026-06-28)

### Bug Fixes

- **backend**: Preserve entrypoint, command, workdir if overridden
  ([`3fb2523`](https://github.com/Quenary/tugtainer/commit/3fb2523a5c3b11962fb849db68089de645a67750))


## v1.30.6 (2026-06-26)

### Bug Fixes

- **security**: Backend notification urls validation
  ([`c0294d0`](https://github.com/Quenary/tugtainer/commit/c0294d0ab64985b135d0c5b566ac30bf8371f9c3))


## v1.30.5 (2026-06-15)

### Bug Fixes

- **backend**: Preserve gpu capabilities and options
  ([`0e1b9f1`](https://github.com/Quenary/tugtainer/commit/0e1b9f151411efd5d8831f8c4fec50979d9ed228))

- **backend**: Rm labels validation
  ([`f710ff3`](https://github.com/Quenary/tugtainer/commit/f710ff384c82fd502ac7c1e9a3ed6e015cb09983))


## v1.30.4 (2026-06-13)

### Bug Fixes

- **frontend**: Show newly added containers without id property
  ([`89797b7`](https://github.com/Quenary/tugtainer/commit/89797b7f3b8c6e867082a142df8c33dd8ed3c232))

- **security**: Make AGENT_SECRET mandatory
  ([`0052a55`](https://github.com/Quenary/tugtainer/commit/0052a5544e187a4d12f771838a8a23ca4afb61cd))


## v1.30.3 (2026-06-11)

### Bug Fixes

- **backend**: OIDC refresh tokens
  ([`91bc17b`](https://github.com/Quenary/tugtainer/commit/91bc17b3c28a40f32da122751e9541c432a272b0))

- **security**: Check OIDC/password auth providers is enabled before trying to login by @finderer
  ([`76371db`](https://github.com/Quenary/tugtainer/commit/76371db679334b002d4af544b0f3b8587ad86f52))


## v1.30.2 (2026-05-20)

### Bug Fixes

- **security**: RCE via notification template injection by @reatva
  ([`619d48f`](https://github.com/Quenary/tugtainer/commit/619d48f045f5abe31d8331c8f3a52dd0cec3656e))


## v1.30.1 (2026-05-19)

### Bug Fixes

- **build**: Node22 in dockerfile for linux/arm/v7 support
  ([`c15389e`](https://github.com/Quenary/tugtainer/commit/c15389ecb2d49be29b9d06b719f250820abd54f3))


## v1.30.0 (2026-05-19)

### Bug Fixes

- **backend**: Manual update of all hosts containers
  ([`e4fbe79`](https://github.com/Quenary/tugtainer/commit/e4fbe79ee2ad34e99f0e028f83165a146782f7d6))

- **backend**: Update_actions_plan with manula override
  ([`218c9f4`](https://github.com/Quenary/tugtainer/commit/218c9f46db345e8eb915ffd7a680753b1e4f927b))

- **frontend**: Concurrent requests
  ([`f2c7b74`](https://github.com/Quenary/tugtainer/commit/f2c7b746615d88e8a257e4091b282f803e4b2df7))

- **frontend**: Redirect to / if no matching routes
  ([`172c776`](https://github.com/Quenary/tugtainer/commit/172c776e94545bf8a1e8e611d8def23ec73bd2dc))

- **frontend**: Settings order in form
  ([`5ed7dbe`](https://github.com/Quenary/tugtainer/commit/5ed7dbe95043e6aa3aa0ed81ea69c498bd989953))

- **frontend**: Update containers/images tables after host action
  ([`00e1d33`](https://github.com/Quenary/tugtainer/commit/00e1d330cb1662de2e91797042eb22cd29b37393))

### Documentation

- Add API section with public endpoints to README
  ([`0ad40c2`](https://github.com/Quenary/tugtainer/commit/0ad40c27840e1d03a32590738a69c63676e2d226))

- Readme update
  ([`eb25e97`](https://github.com/Quenary/tugtainer/commit/eb25e978e73a1b69bbd1752c0e9487fd6c94664d))

### Features

- **backend**: Added image summary and host_enabled to /public/summary
  ([`e57ba2d`](https://github.com/Quenary/tugtainer/commit/e57ba2dd0837760eae8975aeb10d8f660da8330a))

- **backend**: Image inspect api
  ([`fcac1fb`](https://github.com/Quenary/tugtainer/commit/fcac1fbc745eebfce17e71654225dfa01697e806))

- **frontend**: Redefined ui (menu, breadcrumbs, dashboard, ngrx state)
  ([`7d67092`](https://github.com/Quenary/tugtainer/commit/7d67092cba64c420f2360f3259a2188fb6a1b018))

### Performance Improvements

- **backend**: Optimize image list request
  ([`c0fe4a7`](https://github.com/Quenary/tugtainer/commit/c0fe4a70d7f09976041cb8effa460273f1a7140b))


## v1.29.1 (2026-04-26)

### Bug Fixes

- **frontend**: Hosts table overflow/scroll
  ([`19116d2`](https://github.com/Quenary/tugtainer/commit/19116d232c63dfd4b2a3e317e81fa1625bde92dc))


## v1.29.0 (2026-04-23)

### Documentation

- **readme**: Edited Update process section, added Contributing section
  ([`f7c55f0`](https://github.com/Quenary/tugtainer/commit/f7c55f0381a420fcb84e407909c453ea56d12aba))

### Features

- **backend**: /public/update_count endpoint for dashboard/status pages by @ftsiadimos
  ([#177](https://github.com/Quenary/tugtainer/pull/177),
  [`978f053`](https://github.com/Quenary/tugtainer/commit/978f0534c4b147b34e3b24ed7444d5b93eab7303))

- **hosts**: Hide hosts with no matching containers when filtering available
  ([`7666476`](https://github.com/Quenary/tugtainer/commit/76664767283e78d98e87c21835e804a1b271e90e))


## v1.28.3 (2026-04-01)

### Bug Fixes

- **frontend**: Zh translation loading
  ([`071dfd4`](https://github.com/Quenary/tugtainer/commit/071dfd49246583b606b1754f786e662f67f2a4f3))

### Features

- **backend**: Update plan with dependency graph, restart only affected containers
  ([`1a46cdf`](https://github.com/Quenary/tugtainer/commit/1a46cdf6879ca3731dac15a9b1aab3e4b5bcfafb))


## v1.28.2 (2026-04-01)


## v1.28.1 (2026-04-01)

### Bug Fixes

- **build**: Frontend build budgets
  ([`54a5ec9`](https://github.com/Quenary/tugtainer/commit/54a5ec9e3991c0fce8fd4611dc0ba22aa3054bc2))

- **frontend**: PrimeNG v21 Accordion content overflow
  ([`82e40e4`](https://github.com/Quenary/tugtainer/commit/82e40e41bea66106f5c295cbe1ef5709f13d822b))

- **frontend**: Set password form styles
  ([`3829f7f`](https://github.com/Quenary/tugtainer/commit/3829f7f27069583eeed4e97ec9abbcd44bafca63))


## v1.28.0 (2026-03-31)

### Bug Fixes

- **frontend**: Auth page styles
  ([`b763d3c`](https://github.com/Quenary/tugtainer/commit/b763d3c198df74f8b534251c6b7271f46ae6ae46))

- **frontend**: Container card styles
  ([`7b82849`](https://github.com/Quenary/tugtainer/commit/7b82849ae8ded4934a5136757f89802ebaf973f6))

- **frontend**: Menu flicker after navigation
  ([`e162ef8`](https://github.com/Quenary/tugtainer/commit/e162ef81f04770f69cb7e02d70756239d8d2f097))

- **frontend**: Update angular to 21
  ([`082e079`](https://github.com/Quenary/tugtainer/commit/082e079077d9e2f8009f2501f925c7e771947192))

### Features

- **frontend**: Clickable container name
  ([`bafc883`](https://github.com/Quenary/tugtainer/commit/bafc8830a4de3ed827412ca3d1420ed0c62828e4))

- **frontend**: Theme select
  ([`2fe4672`](https://github.com/Quenary/tugtainer/commit/2fe46724c19cfeea6f778dd18983ce5688ca1fec))


## v1.27.0 (2026-03-28)

### Bug Fixes

- Rename env DOCKER_CONFIG_PATH to DOCKER_CONFIG
  ([`51dabf6`](https://github.com/Quenary/tugtainer/commit/51dabf6469a6a6233e0de497e0f3982b07f5eb7b))

- Update container with docker api version <1.44
  ([`0016d2f`](https://github.com/Quenary/tugtainer/commit/0016d2fea2827bcc2046fd81ee1efdcaf9de1c82))

- **backend**: Docker auth flow for HEAD (check) request
  ([`3a402d0`](https://github.com/Quenary/tugtainer/commit/3a402d0bf490d4774ca9e0304d3763edc9c6b51a))

- **backend**: Registry token for HEAD req from config.json
  ([`bd1e89b`](https://github.com/Quenary/tugtainer/commit/bd1e89b9faff6f8b83e934b8af3ae7c58f7fbf01))

### Documentation

- Edited readme
  ([`afc1aa8`](https://github.com/Quenary/tugtainer/commit/afc1aa80eb72aec72a999b5b21405dbbeb14ee4e))

### Features

- Allow check from insecure registries
  ([`9b643e1`](https://github.com/Quenary/tugtainer/commit/9b643e13784e38ef577698feccaf1165322300f3))


## v1.26.0 (2026-03-15)

### Bug Fixes

- **agent**: Command/run result validation error
  ([`ae452f9`](https://github.com/Quenary/tugtainer/commit/ae452f9193e0a53fe51b375b679cfecce813865c))

- **backend**: AgentClient.command.run output handling
  ([`2b3ddd5`](https://github.com/Quenary/tugtainer/commit/2b3ddd59c8493dea8d98be513f330b88aa301a63))

- **backend**: Network endpoint conflict during container recreation
  ([#155](https://github.com/Quenary/tugtainer/pull/155),
  [`14d0b35`](https://github.com/Quenary/tugtainer/commit/14d0b3575e3352e9c2897b6886aaabe5423435ac))

- **backend**: Preserve mac if ipamconfig presented
  ([#156](https://github.com/Quenary/tugtainer/pull/156),
  [`bf847d2`](https://github.com/Quenary/tugtainer/commit/bf847d209d8d1ed4ae678908add3d889fc2963f4))

- **frontend**: Display timezones list on arrow click
  ([#157](https://github.com/Quenary/tugtainer/pull/157),
  [`b855a29`](https://github.com/Quenary/tugtainer/commit/b855a294d8eca60910e1d07934fb35b311efb76b))

### Features

- **backend**: Cache is_update_available request to save gh rate limits
  ([`c144c2c`](https://github.com/Quenary/tugtainer/commit/c144c2cba0640ad6a4f4eafde35fe10f0566c62d))

- **backend**: Check by digest from registry head request
  ([#158](https://github.com/Quenary/tugtainer/pull/158),
  [`34f04c5`](https://github.com/Quenary/tugtainer/commit/34f04c578361f752ffd5d7387d176ee261716cd2))

- **backend**: Jitter for registry requests ([#159](https://github.com/Quenary/tugtainer/pull/159),
  [`3d01121`](https://github.com/Quenary/tugtainer/commit/3d01121f061f310ffd69d7ed11fc6ee3708bbaa3))

- **frontend**: Autofocus on auth forms ([#160](https://github.com/Quenary/tugtainer/pull/160),
  [`d015c30`](https://github.com/Quenary/tugtainer/commit/d015c304a6a0a7614f67236b3744d8ac0284f2d3))


## v1.25.1 (2026-03-12)

### Bug Fixes

- **backend**: Scheduled container update ([#154](https://github.com/Quenary/tugtainer/pull/154),
  [`c809010`](https://github.com/Quenary/tugtainer/commit/c809010f368181665d157b4aa82148cd39ddde56))


## v1.25.0 (2026-03-05)

### Features

- Separate crontab for check/update ([#144](https://github.com/Quenary/tugtainer/pull/144),
  [`c6d1ecd`](https://github.com/Quenary/tugtainer/commit/c6d1ecd87b732d5f0555af64629e76b8cea9cf47))


## v1.24.1 (2026-03-02)

### Bug Fixes

- **backend**: Mqtt notification
  ([`f9949c8`](https://github.com/Quenary/tugtainer/commit/f9949c89a327bc351ac3080e6ec39df85b1b42b2))

- **frontend**: Actions error (read properties of null)
  ([`ef0b69e`](https://github.com/Quenary/tugtainer/commit/ef0b69ecd8c91cdfcdeeea2d264b28b07181001f))

- **frontend**: Images page loading
  ([`63d9ceb`](https://github.com/Quenary/tugtainer/commit/63d9cebdd91c4915b4fe46468f0c6208a2b16d1a))

- **frontend**: Removed circular icon from containers page
  ([`064a06f`](https://github.com/Quenary/tugtainer/commit/064a06f008b3def7171046e3ab63ae92e9b79d00))


## v1.24.0 (2026-02-25)

### Bug Fixes

- Preserve host IP in port bindings during container recreation
  ([#125](https://github.com/Quenary/tugtainer/pull/125),
  [`1328374`](https://github.com/Quenary/tugtainer/commit/13283749311cd0dbc59197bad0e5e0f426c8fc2c))

### Features

- Add trust_env=True to aiohttp ([#120](https://github.com/Quenary/tugtainer/pull/120),
  [`3dfc433`](https://github.com/Quenary/tugtainer/commit/3dfc4336fbf07f68e16ed62e4b2f75e058410ea0))


## v1.23.1 (2026-02-03)

### Bug Fixes

- **frontend**: Ssl flag default value (host creation 422 error)
  ([#113](https://github.com/Quenary/tugtainer/pull/113),
  [`927283f`](https://github.com/Quenary/tugtainer/commit/927283fb52d8974a64f2eaab375ded9a82bdbd56))


## v1.23.0 (2026-02-03)

### Features

- GH_TOKEN env var ([#112](https://github.com/Quenary/tugtainer/pull/112),
  [`86ceb33`](https://github.com/Quenary/tugtainer/commit/86ceb3340402713abe78f48fc70918ae0bd39f33))


## v1.22.0 (2026-01-31)

### Features

- Update only running containers switch ([#108](https://github.com/Quenary/tugtainer/pull/108),
  [`2edba3b`](https://github.com/Quenary/tugtainer/commit/2edba3b09ca092ec0ae32ef8274c695d488f87af))


## v1.21.1 (2026-01-31)

### Bug Fixes

- **backend**: Apply all env vars from old to new container
  ([`8519367`](https://github.com/Quenary/tugtainer/commit/8519367e8ebd6fc0fe2eb7a4422e804ef89ddfcc))

- **backend**: Updating containers with available(notified) status (if intended)
  ([`64717c5`](https://github.com/Quenary/tugtainer/commit/64717c55a5679b2160bd3a77f02dcf2382675b26))


## v1.21.0 (2026-01-30)

### Features

- View container logs
  ([`e86f75a`](https://github.com/Quenary/tugtainer/commit/e86f75abd5e558886030e217bf4c4217397a0dfa))


## v1.20.0 (2026-01-29)

### Features

- Basic container state control ([#104](https://github.com/Quenary/tugtainer/pull/104),
  [`52a4f90`](https://github.com/Quenary/tugtainer/commit/52a4f901395ac7a88dc166bf146c4cdc6360252d))


## v1.19.0 (2026-01-27)

### Features

- Toggle host ssl verification ([#103](https://github.com/Quenary/tugtainer/pull/103),
  [`7f47bab`](https://github.com/Quenary/tugtainer/commit/7f47babb4d25162ab2834cedc8b4eaeb4cbcab06))


## v1.18.0 (2026-01-26)

### Features

- **backend**: Hosts summary endpoint ([#97](https://github.com/Quenary/tugtainer/pull/97),
  [`f0235b3`](https://github.com/Quenary/tugtainer/commit/f0235b337b164b2092b91faf716858b6f80b00e7))


## v1.17.5 (2026-01-26)

### Bug Fixes

- Duplicate supervisord logs [skip ci]
  ([`3477d08`](https://github.com/Quenary/tugtainer/commit/3477d08e21e61da08d55d837998ccb870031069b))

- **backend**: Add local agent entry on initial run when using socket-proxy
  ([`aae46a8`](https://github.com/Quenary/tugtainer/commit/aae46a8292b35072e03ac629f51c82ae8370c2af))


## v1.17.4 (2026-01-25)

### Bug Fixes

- **backend**: Re-request digests of local image if missing image_id in db
  ([`b1ab824`](https://github.com/Quenary/tugtainer/commit/b1ab8245b8f6b69cdd4c9d18c93607f433e7d8f5))


## v1.17.3 (2026-01-24)

### Bug Fixes

- **backend**: Add packaging module dep
  ([`89fa839`](https://github.com/Quenary/tugtainer/commit/89fa8397ed6861e547e865cf3a8d0fcce40b0d54))

### Documentation

- Ghcr reg in readme and docker-compose
  ([`67c8966`](https://github.com/Quenary/tugtainer/commit/67c896620d6c7bc059623f268e12acf5759459f7))


## v1.17.2 (2026-01-24)

### Bug Fixes

- Tugtainer update check by github releases
  ([`20b4ef3`](https://github.com/Quenary/tugtainer/commit/20b4ef36c89ed8b782e33c8379946a5759b263b7))

- **backend**: Request local image digests if image changed
  ([`0520f55`](https://github.com/Quenary/tugtainer/commit/0520f55746b70cf7f2a1421d2c73ad4d0a0f8821))


## v1.17.1 (2026-01-22)

### Bug Fixes

- **frontend**: Host's agent address validation
  ([#99](https://github.com/Quenary/tugtainer/pull/99),
  [`f3b8bdf`](https://github.com/Quenary/tugtainer/commit/f3b8bdfc6e2d38260c99c6e83d8ffe7e4a656282))


## v1.17.0 (2026-01-22)

### Features

- Check by manifests, don't pull images before updating
  ([#98](https://github.com/Quenary/tugtainer/pull/98),
  [`ffc053f`](https://github.com/Quenary/tugtainer/commit/ffc053f861b5201dfddb9bf48bc91a5b6ab3e8e3))


## v1.16.1 (2026-01-18)

### Bug Fixes

- **backend**: Send password in request body instead of URL query parameter
  ([`9d23bf4`](https://github.com/Quenary/tugtainer/commit/9d23bf40ac1d39005582abfcf0a84753a4e29d52))

- **frontend**: Send password in request body instead of URL query parameter
  ([`9d23bf4`](https://github.com/Quenary/tugtainer/commit/9d23bf40ac1d39005582abfcf0a84753a4e29d52))


## v1.16.0 (2026-01-13)

### Features

- Ability to disable authentication ([#94](https://github.com/Quenary/tugtainer/pull/94),
  [`19ef5e5`](https://github.com/Quenary/tugtainer/commit/19ef5e5b41ca682fb457e764a9f2ac31d336863e))


## v1.15.2 (2026-01-12)

### Bug Fixes

- **backend**: Preserve static ips ([#79](https://github.com/Quenary/tugtainer/pull/79),
  [`caf7d77`](https://github.com/Quenary/tugtainer/commit/caf7d77534f0f82eb34c83041578f4dcdf9ca613))


## v1.15.1 (2025-12-24)

### Bug Fixes

- **agent**: RCE vulnerability in api/command/run
  ([#88](https://github.com/Quenary/tugtainer/pull/88),
  [`dbb17d8`](https://github.com/Quenary/tugtainer/commit/dbb17d843e30fd7509acf0328c913dcb42f40831))


## v1.15.0 (2025-12-15)

### Features

- Ability to disable internal tugtainer-agent ([#83](https://github.com/Quenary/tugtainer/pull/83),
  [`0845c10`](https://github.com/Quenary/tugtainer/commit/0845c1014ac80a8935fe89f20fa158d0faf15466))


## v1.14.4 (2025-12-07)

### Bug Fixes

- **backend**: Update only 'running' containers
  ([#80](https://github.com/Quenary/tugtainer/pull/80),
  [`6590610`](https://github.com/Quenary/tugtainer/commit/65906105a0cfc0e5422ee68447fd09e735b32dd4))


## v1.14.3 (2025-12-01)

### Bug Fixes

- Detailed agent errors on frontend ([#76](https://github.com/Quenary/tugtainer/pull/76),
  [`1f2e3e5`](https://github.com/Quenary/tugtainer/commit/1f2e3e5d0031b4e30dfa3b43e182ac1f518e613a))

### Documentation

- Edited readme [skip ci]
  ([`1dec725`](https://github.com/Quenary/tugtainer/commit/1dec7255e28ac1edeb37102da25ec5e768d2deff))


## v1.14.2 (2025-12-01)

### Bug Fixes

- **ci**: Semantic-release build command
  ([`f438900`](https://github.com/Quenary/tugtainer/commit/f4389005e8346b092de4c6c36a5c8ca5d6be6d63))


## v1.14.1 (2025-12-01)

### Bug Fixes

- **ci**: Update version in uv.lock on semantic-release
  ([`c5260ba`](https://github.com/Quenary/tugtainer/commit/c5260ba1bc4b579478092c87c403ab0ae41dfbeb))


## v1.14.0 (2025-12-01)

### Features

- Container card, ui imp, minor fixes ([#75](https://github.com/Quenary/tugtainer/pull/75),
  [`dca5d8f`](https://github.com/Quenary/tugtainer/commit/dca5d8f7361ef9b303310a068cd46ac96d1427a9))


## v1.13.1 (2025-11-28)

### Bug Fixes

- **build**: Fixed uv lock file error
  ([`2556293`](https://github.com/Quenary/tugtainer/commit/2556293270472dcc2440a8aa11714bfdecde2552))

- **build**: Fixed uv lock file error
  ([`6c2df78`](https://github.com/Quenary/tugtainer/commit/6c2df78908ad67a4bb2936646dbe285fe8c0adc7))


## v1.13.0 (2025-11-28)

### Features

- Refine notifications ([#73](https://github.com/Quenary/tugtainer/pull/73),
  [`156e576`](https://github.com/Quenary/tugtainer/commit/156e576656d19d788af1ca5de57b6bbffa1e6d8d))


## v1.12.2 (2025-11-21)

### Bug Fixes

- **build**: Updated uv lock
  ([`24f4d74`](https://github.com/Quenary/tugtainer/commit/24f4d74fab583d9a229f3885e98182fcabece7da))


## v1.12.1 (2025-11-21)

### Bug Fixes

- **backend**: Is_authorized not awaited [skip ci]
  ([`196fc0d`](https://github.com/Quenary/tugtainer/commit/196fc0d2226db58d44e1fabba7a42058d25239dd))

### Documentation

- Added note about private registries
  ([`d272b16`](https://github.com/Quenary/tugtainer/commit/d272b1633d07fbbc8b1735109590d4aaf6520a3a))


## v1.12.0 (2025-11-19)

### Features

- Configurable healthcheck timeout (host setting)
  ([#67](https://github.com/Quenary/tugtainer/pull/67),
  [`2f8f59d`](https://github.com/Quenary/tugtainer/commit/2f8f59d677101a3f13faedc8c832307c8040f277))


## v1.11.0 (2025-11-19)

### Bug Fixes

- **frontend**: Refine Chinese translation (#63) by @doubleJazzCat [skip ci]
  ([`68eadab`](https://github.com/Quenary/tugtainer/commit/68eadab0a9872393163a545200d1c5d607fea09c))

- **frontend**: Sort order badges style [skip ci]
  ([`7d92a6f`](https://github.com/Quenary/tugtainer/commit/7d92a6fc6b823bf4672bc0dadd2949c9124297c2))

### Features

- GHCR images, build optimizations ([#65](https://github.com/Quenary/tugtainer/pull/65),
  [`3dd6792`](https://github.com/Quenary/tugtainer/commit/3dd67921f698bdad601e6738167296f1f219464b))


## v1.10.0 (2025-11-18)

### Features

- --all flag for image prune ([#62](https://github.com/Quenary/tugtainer/pull/62),
  [`151aca1`](https://github.com/Quenary/tugtainer/commit/151aca139eb6496e7ae38b6817ffe54294a4953c))


## v1.9.0 (2025-11-17)

### Bug Fixes

- **frontend**: Translations loading ([#61](https://github.com/Quenary/tugtainer/pull/61),
  [`886ac9f`](https://github.com/Quenary/tugtainer/commit/886ac9f982789e5309d68cc79c1fbb030f77a9d7))

### Documentation

- Create FUNDING.yml [skip ci]
  ([`5c7704c`](https://github.com/Quenary/tugtainer/commit/5c7704c18c895270bc7848f4f0dabb9a818c9682))

- Social preview, readme, icon [skip ci]
  ([`104ffb7`](https://github.com/Quenary/tugtainer/commit/104ffb711c16ba2cd81bfac3c8cc793f85d1f6a5))

### Features

- **frontend**: Add Chinese translation (#60) [skip ci]
  ([`bd09889`](https://github.com/Quenary/tugtainer/commit/bd0988917957b8be7d984c9cf3cc3c49c07f88ac))


## v1.8.0 (2025-11-16)

### Features

- Custom labels (protected, depends_on) ([#59](https://github.com/Quenary/tugtainer/pull/59),
  [`c27a5dd`](https://github.com/Quenary/tugtainer/commit/c27a5dd530bd6dfe0ffbee09cc02da2ab9b3502e))


## v1.7.1 (2025-11-16)

### Bug Fixes

- **backend**: OIDC scope parameter bug
  ([`7b302c7`](https://github.com/Quenary/tugtainer/commit/7b302c7c1e468b28c8a3d06e2b299026f8d11fa1))

### Documentation

- Readme note about auth [skip ci]
  ([`d3e9365`](https://github.com/Quenary/tugtainer/commit/d3e9365933c5fd9c7ec26523fb52bf1b77004582))


## v1.7.0 (2025-11-08)

### Features

- **ci**: Linux/arm/v7 support
  ([`a2ec7ca`](https://github.com/Quenary/tugtainer/commit/a2ec7cab97743a6884a2efb9a28db7f8aa929dc9))


## v1.6.0 (2025-11-08)

### Documentation

- Note about updating agent/proxy [skip ci]
  ([`d781e95`](https://github.com/Quenary/tugtainer/commit/d781e95f148eeadce33cd721e67b70a757cc159a))

### Features

- OIDC authentication ([#33](https://github.com/Quenary/tugtainer/pull/33),
  [`af45323`](https://github.com/Quenary/tugtainer/commit/af4532302aec8d18945ec5dc7c47a78c142b9a21))


## v1.5.3 (2025-11-04)

### Bug Fixes

- 401 (424) error if agent reverse proxied
  ([`d7dbf96`](https://github.com/Quenary/tugtainer/commit/d7dbf967c442a2241da86e97fabe51d1d7b95945))


## v1.5.2 (2025-11-02)

### Bug Fixes

- **backend**: Notification body missing
  ([`08833b6`](https://github.com/Quenary/tugtainer/commit/08833b6ac0567e8e874956199d8cebcb1eb9fe43))


## v1.5.1 (2025-11-01)

### Bug Fixes

- **backend**: Notification formatting
  ([`5bddde0`](https://github.com/Quenary/tugtainer/commit/5bddde0d2c39a4e780e577fe7ef42b517186fc29))


## v1.5.0 (2025-10-31)

### Features

- Tugtainer agent ([#34](https://github.com/Quenary/tugtainer/pull/34),
  [`32ed9bf`](https://github.com/Quenary/tugtainer/commit/32ed9bffee440e24fd631d3c32faf189941c05fe))


## v1.4.2 (2025-10-26)

### Bug Fixes

- Incorrect update available hint
  ([`8d858e2`](https://github.com/Quenary/tugtainer/commit/8d858e2a5c620edd822a3ee843061dd03df4f29b))


## v1.4.1 (2025-10-25)

### Bug Fixes

- Incorrect version of the app
  ([`98eab34`](https://github.com/Quenary/tugtainer/commit/98eab348f67e62e42325c36fa40f940beff1fb18))


## v1.4.0 (2025-10-25)

### Documentation

- Add desc of check/update process
  ([`013d77b`](https://github.com/Quenary/tugtainer/commit/013d77b51f15adc8608767cc56ee96cd310c01f2))

- Readme edit
  ([`cfca4f1`](https://github.com/Quenary/tugtainer/commit/cfca4f12944502062c997ae317d11a18f6783b5a))

### Features

- Composed containers
  ([`d6ec893`](https://github.com/Quenary/tugtainer/commit/d6ec893c9e1c6013af8deb2cac990569306f930f))

- Log filter for frequent api calls
  ([`46f54cf`](https://github.com/Quenary/tugtainer/commit/46f54cf3e6d825c30801459e59da1c1a20683a56))


## v1.3.0 (2025-10-24)

### Documentation

- Readme, screenshots [skip ci]
  ([`11030a3`](https://github.com/Quenary/tugtainer/commit/11030a3c388f9c931a1e2ad299e86d94e0e2bf17))

### Features

- Enable arm64 build for docker image
  ([`61066d9`](https://github.com/Quenary/tugtainer/commit/61066d991d15867f0791876001c990d26f479674))


## v1.2.3 (2025-10-21)

### Bug Fixes

- **backend**: Apprise interpret escapes, logging
  ([`19a5d46`](https://github.com/Quenary/tugtainer/commit/19a5d46b06ea8f0b114a44a5439c078314752c7c))


## v1.2.2 (2025-10-20)

### Bug Fixes

- I18n after update
  ([`60fdfb8`](https://github.com/Quenary/tugtainer/commit/60fdfb83280641181ff88f13f26088bfbcf0fc4d))


## v1.2.1 (2025-10-20)

### Bug Fixes

- Conflict in networking settings
  ([`3c94ed2`](https://github.com/Quenary/tugtainer/commit/3c94ed2de5728f8034cc7e8bfef2e20b425124df))

### Documentation

- Readme edit
  ([`5c95d03`](https://github.com/Quenary/tugtainer/commit/5c95d0321e55eef926322b00087c0e320cea179a))

- Readme edit
  ([`7bc4baf`](https://github.com/Quenary/tugtainer/commit/7bc4baf280dca2e76e7d8f10b8b247b97606c987))


## v1.2.0 (2025-10-18)

### Bug Fixes

- Preserve gpus
  ([`0cbe7b8`](https://github.com/Quenary/tugtainer/commit/0cbe7b855b1ddc82e671ddb34637dea7a7eedfe3))

### Features

- Container exit code
  ([`0bca164`](https://github.com/Quenary/tugtainer/commit/0bca1642d5d88830238cdfb70c07348058e76884))

- Multiple host support
  ([`c1c9234`](https://github.com/Quenary/tugtainer/commit/c1c923434190a2f2918ad84edd17507a20c64732))

- Multiple host support
  ([`1279150`](https://github.com/Quenary/tugtainer/commit/12791509d8c6bbf91af3f469a22bfaf94358f6b8))

- Multiple host support
  ([`092a355`](https://github.com/Quenary/tugtainer/commit/092a35538734ce51c14b02ef437cf40acb25ac25))

- Multiple host support
  ([`9cd9176`](https://github.com/Quenary/tugtainer/commit/9cd91766eb787551c718fb24fcd89d9a6d0cde14))

- Multiple host support
  ([`7a86509`](https://github.com/Quenary/tugtainer/commit/7a86509652362bc38345257a6210505d621707f7))

- Multiple host support
  ([`c774988`](https://github.com/Quenary/tugtainer/commit/c7749881532d2b75db782fec88b452d7eca723cf))

- Multiple host support
  ([`a9cc38b`](https://github.com/Quenary/tugtainer/commit/a9cc38ba237ef0a4f48901f4914d6cb1cb6c0d6a))

- Multiple host support
  ([`801886d`](https://github.com/Quenary/tugtainer/commit/801886df3d7d5e8912fbdb56c6ca0b2f7f2afaad))

- Prune res in modal
  ([`e630ee9`](https://github.com/Quenary/tugtainer/commit/e630ee96180cc759531cd154e780f9442e3b3019))


## v1.1.6 (2025-10-10)

### Bug Fixes

- **backend**: Log config options
  ([`77da3e6`](https://github.com/Quenary/tugtainer/commit/77da3e6c5e77284ac601a9ede68b0a1e633b0102))


## v1.1.5 (2025-10-10)

### Bug Fixes

- **backend**: Preserve aliases and multiple networks
  ([`9489a0c`](https://github.com/Quenary/tugtainer/commit/9489a0c7ff36a67f6061c5b5e04b56dfd916bae0))


## v1.1.4 (2025-10-10)

### Bug Fixes

- Install docker cli in image
  ([`e93d891`](https://github.com/Quenary/tugtainer/commit/e93d89121c3b0d1a24d471da1dbcae11c680250e))


## v1.1.3 (2025-10-10)

### Bug Fixes

- **backend**: Local image check error
  ([`e6a5248`](https://github.com/Quenary/tugtainer/commit/e6a5248de357870ab90f299253f4978cb8d427c0))

- **backend**: Potential error if cmd/entrypoint/workdir changed
  ([`d7b7441`](https://github.com/Quenary/tugtainer/commit/d7b7441083f34aaa78d2301be00de2469b09bd40))

- **backend**: Potential error with invalid labels keys
  ([`c03b937`](https://github.com/Quenary/tugtainer/commit/c03b9373880b7f58783f5192fa6a4a7356d8c177))

- **backend**: Python_on_whales migration fixes
  ([`e8e2353`](https://github.com/Quenary/tugtainer/commit/e8e23532f7bbe4ec780666b015bdbb74d857b301))

### Documentation

- Readme
  ([`0a408ac`](https://github.com/Quenary/tugtainer/commit/0a408acb8d622d69c21ee77a7a06264d53d312e7))

- Readme
  ([`64189ec`](https://github.com/Quenary/tugtainer/commit/64189eca198af97a33fa091367f2aed50a250f86))

- Readme
  ([`2a485cf`](https://github.com/Quenary/tugtainer/commit/2a485cfbb81609046177f23458670f0883e13ab8))

- Readme
  ([`6355bfe`](https://github.com/Quenary/tugtainer/commit/6355bfe3e677451fbc5e8428f471f955a4a904f4))


## v1.1.2 (2025-10-06)

### Bug Fixes

- **frontend**: Cmd in new version dialog
  ([`3e8e970`](https://github.com/Quenary/tugtainer/commit/3e8e970f9b50641da32591c85a0dbca4b6212bf1))


## v1.1.1 (2025-10-06)

### Bug Fixes

- **frontend**: Prune success toast unit
  ([`c0fe4b5`](https://github.com/Quenary/tugtainer/commit/c0fe4b549c2991da341a628f90b300a3ce0017fb))


## v1.1.0 (2025-10-06)

### Bug Fixes

- Dt removed from nitification
  ([`45d00ac`](https://github.com/Quenary/tugtainer/commit/45d00ace971f8988108b3c966220d0e53c5f1af4))

- Settings enum
  ([`3842cd7`](https://github.com/Quenary/tugtainer/commit/3842cd714ff998777ddc8913824aec70ec0e10a2))

- **frontend**: App settings presentation
  ([`4706a3e`](https://github.com/Quenary/tugtainer/commit/4706a3e2e88a9240611aa6af79c74a50b063db72))

- **frontend**: Check progress rendering
  ([`c031d63`](https://github.com/Quenary/tugtainer/commit/c031d63db62066bb79334413877d92b02229fc1d))

### Features

- Images
  ([`b810c05`](https://github.com/Quenary/tugtainer/commit/b810c052be4539a3accd1f7c5f412bd1736daef8))

- **backend**: Scheduled prune
  ([`c3b87ef`](https://github.com/Quenary/tugtainer/commit/c3b87ef4ff48f043a2e496f3728f6795f3279c65))

- **frontend**: Add cont multisort
  ([`f4df035`](https://github.com/Quenary/tugtainer/commit/f4df035bb52a21056564a274612522b1a3acdf43))

- **frontend**: Check complete dialog
  ([`97b200f`](https://github.com/Quenary/tugtainer/commit/97b200f719171295d5ee3266e57fa53f10f14a9d))


## v1.0.3 (2025-10-04)

### Bug Fixes

- **backend**: Container check
  ([`8797d28`](https://github.com/Quenary/tugtainer/commit/8797d28f593e3bde2e83febddbf71397653be5e1))


## v1.0.2 (2025-10-02)

### Bug Fixes

- **backend**: Self container detection
  ([`0ec7703`](https://github.com/Quenary/tugtainer/commit/0ec77034238d66c0a12feef00dff7da681e78026))


## v1.0.1 (2025-10-01)

### Bug Fixes

- **backend**: Check image digest, choose registry
  ([`258efa9`](https://github.com/Quenary/tugtainer/commit/258efa98e20a83204211db0a8c2f494acb8a0c78))

### Documentation

- Docker.sock in readme
  ([`2db72ca`](https://github.com/Quenary/tugtainer/commit/2db72ca6cee65348ed2857729528ca2570d48ebe))


## v1.0.0 (2025-10-01)

- Initial Release
