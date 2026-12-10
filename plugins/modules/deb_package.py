#!/usr/bin/python

# copyright (c) 2026, Chris Taylor
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)


DOCUMENTATION = r"""
---
module: deb_package
short_description: Manage deb packages of a pulp api server instance
description:
  - "This performs Create/Read/Remove operations on deb packages in the context of a repository."
options:
  sha256:
    description:
      - sha256 digest of the deb package content to query or manipulate
    type: str
    aliases:
      - digest
  file:
    description:
      - A path to a file to be uploaded as the new package.
      - Alternatively this is used to calculate the checksum of the file to be removed.
    type: path
  chunk_size:
    description:
      - Chunk size in bytes used to upload the file.
    type: int
    default: 33554432
  repository:
    description:
      - The repository in which the content should be present or absent.
    type: str
  package:
    description:
      - Name of the deb package to query or remove.
      - Fails if more than one package in the repository matches.
      - Mutually exclusive with I(file).
    type: str
    version_added: "0.5.0"
  version:
    description:
      - Version of the deb package to query or remove.
      - Requires I(package).
    type: str
    version_added: "0.5.0"
  architecture:
    description:
      - Architecture of the deb package to query or remove.
      - Requires I(package).
    type: str
    version_added: "0.5.0"
extends_documentation_fragment:
  - pulp.squeezer.pulp.entity_state
  - pulp.squeezer.pulp
author:
  - Chris Taylor (@chtaylo2)
  - Jacob Floyd (@cognifloyd)
  - Daniel Ziegenberg (@ziegenberg)
  - Matthias Dellweg (@mdellweg)
"""

EXAMPLES = r"""
- name: "Read list of deb packages from pulp api server"
  deb_package:
    api_url: "localhost:24817"
    username: "admin"
    password: "password"
  register: "content_status"
- name: "Report pulp deb packages"
  debug:
    var: "content_status"
- name: "Create a deb package"
  deb_package:
    api_url: "localhost:24817"
    username: "admin"
    password: "password"
    sha256: "0000111122223333444455556666777788889999aaaabbbbccccddddeeeeffff"
    file: "data/important_package.deb"
    repository: "target_repository"
    state: "present"
- name: "Remove a deb package by name and version"
  deb_package:
    api_url: "localhost:24817"
    username: "admin"
    password: "password"
    package: "important-package"
    version: "1.2.3-1"
    architecture: "amd64"
    repository: "target_repository"
    state: "absent"
"""

RETURN = r"""
  packages:
    description: "List of deb packages"
    type: "list"
    returned: "when digest, file and package are not given"
  package:
    description: "The deb package details"
    type: "dict"
    returned: "when digest, file or package are given"
"""

import os
import traceback

from ansible_collections.pulp.squeezer.plugins.module_utils.pulp_glue import (
    PulpEntityAnsibleModule,
    SqueezerException,
)

try:
    from pulp_glue.deb.context import PulpAptRepositoryContext, PulpDebPackageContext

    PULP_GLUE_IMPORT_ERR = None

except ImportError:
    PULP_GLUE_IMPORT_ERR = traceback.format_exc()
    PulpDebPackageContext = None

LOOKUP_KEYS = ["package", "version", "architecture"]


def main():
    with PulpEntityAnsibleModule(
        context_class=PulpDebPackageContext,
        entity_singular="package",
        entity_plural="packages",
        import_errors=[("pulp-glue-deb", PULP_GLUE_IMPORT_ERR)],
        argument_spec={
            "sha256": {"aliases": ["digest"]},
            "file": {"type": "path"},
            "chunk_size": {"type": "int", "default": 33554432},
            "repository": {},
            **{key: {} for key in LOOKUP_KEYS},
        },
        required_if=[
            ("state", "present", ["file", "repository"]),
            ("state", "absent", ["repository"]),
        ],
        mutually_exclusive=[("file", "package")],
        required_by={key: "package" for key in LOOKUP_KEYS if key != "package"},
    ) as module:
        sha256 = module.params["sha256"]
        if module.params["file"]:
            if not os.path.exists(module.params["file"]):
                raise SqueezerException("File not found.")
            file_sha256 = module.sha256(module.params["file"])
            if sha256:
                if sha256 != file_sha256:
                    raise SqueezerException("File checksum mismatch.")
            else:
                sha256 = file_sha256

        lookup = {key: module.params[key] for key in LOOKUP_KEYS if module.params[key] is not None}
        if sha256 is None and module.state == "absent" and "package" not in lookup:
            raise SqueezerException(
                "One of 'file', 'sha256' and 'package' is required if 'state' is 'absent'."
            )

        if lookup:
            natural_key = {"sha256": sha256, **lookup} if sha256 else lookup
        else:
            natural_key = {"sha256": sha256}
        desired_attributes = {}
        defaults = {
            "file": module.params["file"],
            "chunk_size": module.params["chunk_size"],
        }

        if module.params["repository"]:
            module.context.repository_ctx = PulpAptRepositoryContext(
                module.pulp_ctx, entity={"name": module.params["repository"]}
            )

        module.process(natural_key, desired_attributes, defaults=defaults)


if __name__ == "__main__":
    main()
