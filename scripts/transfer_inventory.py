"""Import public Java main sources as offline snapshots. Never extract archives or run upstream code."""

import argparse
import hashlib
import json
import re
import subprocess
import tarfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lab.v2.index import require

GROUPS = {
    "apache": """commons-lang commons-math commons-collections commons-text commons-csv commons-cli commons-codec commons-compress commons-dbcp commons-pool commons-beanutils commons-configuration commons-io commons-fileupload commons-net commons-validator commons-exec commons-rng commons-numbers commons-statistics commons-geometry commons-imaging commons-bcel commons-jexl commons-vfs commons-email commons-logging commons-digester commons-dbutils commons-parent maven maven-resolver maven-shared-utils maven-compiler-plugin maven-surefire maven-jar-plugin maven-resources-plugin maven-shade-plugin maven-dependency-plugin maven-enforcer maven-clean-plugin maven-install-plugin maven-deploy-plugin maven-site-plugin maven-archiver maven-filtering maven-javadoc-plugin maven-war-plugin maven-checkstyle-plugin maven-assembly-plugin maven-antrun-plugin logging-log4j2 avro parquet-java calcite arrow-java pdfbox tika lucene kafka flink""",
    "FasterXML": """jackson-core jackson-databind jackson-annotations jackson-dataformat-xml jackson-dataformats-text jackson-dataformats-binary jackson-module-kotlin jackson-modules-base jackson-modules-java8 jackson-datatype-joda""",
    "google": "gson guava guice auto jimfs error-prone truth dagger",
    "spring-projects": "spring-framework spring-data-commons spring-data-jpa spring-data-mongodb spring-data-redis spring-data-rest spring-integration spring-batch spring-retry spring-kafka spring-amqp spring-webflow spring-ws",
    "eclipse-collections": "eclipse-collections",
    "JodaOrg": "joda-time joda-money",
    "jfree": "jfreechart",
    "junit-team": "junit4 junit-framework",
    "mockito": "mockito",
    "assertj": "assertj",
    "awaitility": "awaitility",
    "hamcrest": "JavaHamcrest",
    "jhy": "jsoup",
    "qos-ch": "slf4j logback",
    "mybatis": "mybatis-3 spring generator",
    "mapstruct": "mapstruct",
    "openfeign": "feign",
    "reactor": "reactor-core reactor-netty",
    "ReactiveX": "RxJava",
    "vavr-io": "vavr",
    "jOOQ": "jOOQ",
}


def fetch(root, record):
    repo, rev = record
    require(
        re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and ".." not in repo, "invalid origin"
    )
    name = repo.replace("/", "--")
    output = root / name
    receipt = root / (name + ".json")
    if receipt.exists():
        row = json.loads(receipt.read_text())
        require(not rev or rev == row["revision"], "changed revision")
        return row
    try:
        if not rev:
            rev = (
                subprocess.check_output(
                    ["git", "ls-remote", f"https://github.com/{repo}.git", "HEAD"],
                    timeout=25,
                    stderr=subprocess.DEVNULL,
                )
                .decode()
                .split()[0]
            )
        require(re.fullmatch("[0-9a-f]{40}", rev), "invalid revision")
        hashes = {}
        lines = 0
        skipped = {}
        output.mkdir(exist_ok=True)
        url = f"https://codeload.github.com/{repo}/tar.gz/{rev}"
        with (
            urllib.request.urlopen(url, timeout=90) as response,
            tarfile.open(fileobj=response, mode="r|gz") as archive,
        ):
            for member in archive:
                if not member.isfile() or "/" not in member.name:
                    continue
                p = member.name.split("/", 1)[1]
                if not (
                    "/src/main/java/" in "/" + p
                    and p.endswith(".java")
                    or p == "pom.xml"
                ):
                    continue
                if member.size > 1000000 or not re.fullmatch(
                    r"[\w-][\w.-]*(?:/[\w-][\w.-]*)*", p
                ):
                    skipped[p] = "path or size"
                    continue
                raw = archive.extractfile(member).read()
                if b"\0" in raw:
                    skipped[p] = "binary"
                    continue
                try:
                    raw.decode()
                except UnicodeError:
                    skipped[p] = "encoding"
                    continue
                dst = output / p
                require(dst.resolve() == dst, "unexpected symlink")
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(raw)
                hashes[p] = hashlib.sha256(raw).hexdigest()
                if p.endswith(".java"):
                    lines += len(raw.splitlines())
        row = {
            "origin": repo,
            "revision": rev,
            "hashes": hashes,
            "javaLines": lines,
            "skipped": skipped,
        }
        receipt.write_text(json.dumps(row, sort_keys=True))
        return row
    except (
        OSError,
        subprocess.SubprocessError,
        tarfile.TarError,
        IndexError,
        EOFError,
    ) as exc:
        return {"origin": repo, "revision": rev, "reason": type(exc).__name__}


def collect(root, records):
    root = root.resolve()
    root.mkdir(exist_ok=True, parents=True)
    config = {"root": ".", "repos": {}}
    log = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in pool.map(lambda r: fetch(root, r), records):
            name = row["origin"].replace("/", "--")
            hashes = row.pop("hashes", {})
            log.append({**row, "files": len(hashes)})
            print(name, row.get("javaLines", row.get("reason")), flush=True)
            if row.get("javaLines"):
                config["repos"][name] = {
                    "paths": sorted(hashes),
                    "hashes": hashes,
                    "revision": row["revision"],
                    "active": None,
                }
    (root / "inventory.json").write_text(json.dumps(config, sort_keys=True))
    (root / "receipts.json").write_text(json.dumps(log, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pins", type=Path)
    args = parser.parse_args()
    records = (
        [
            (row["origin"], row["revision"])
            for row in json.loads(args.pins.read_text())
            if row.get("javaLines")
        ]
        if args.pins
        else [
            (owner + "/" + name, None)
            for owner, names in GROUPS.items()
            for name in names.split()
        ]
    )
    collect(args.root, records)
