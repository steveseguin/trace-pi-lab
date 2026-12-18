# Work computer installation check

The tested Linux x86-64 archive was built from commit `0f403051ad27256765ff42733964d2d941c73676`. Its SHA-256 is `a62bfcdd4450f004079a3808cf43252c274d6ae622f3ea0db3ce7eb8d2123336`.

After checksum verification and extraction, the manual installer prepared a cross-repository prompt without inference. The standard installer then passed its single loopback self-check. All 134 repository tests passed. Run the following from the development checkout to repeat the isolated [CLI check](installation.json) on an installed kit.

```sh
.venv/bin/python -m scripts.onsite_smoke /path/to/installed-kit
```

The harness created 100 temporary Git repositories from 50 copies of the same sender and receiver pair with different channel names. All 100 prompts included the correct partner. The second inventory pass reused all 100 files. A single simulated manual answer left 99 pending. Two concurrent Pi workers completed four calls to a local test fixture. Repeating the same live command returned identical ledger output. Usage came from the fixture. The fixture always answers uncertain.

This checks installation, retrieval in a repeated pattern, manual collection and dispatch. It cannot establish real model accuracy, site compatibility, deployment knowledge or discovery yield. No enterprise source, hosted model or real provider token was used for this check.
