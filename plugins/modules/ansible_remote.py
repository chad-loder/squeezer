#!/usr/bin/python

# copyright (c) 2019, Matthias Dellweg
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)


DOCUMENTATION = r"""
---
module: ansible_remote
short_description: Manage ansible remotes of a pulp api server instance
description:
  - This performs CRUD operations on ansible remotes in a pulp api server instance.
options:
  content_type:
    description:
      - Content type of the remote
    type: str
    choices:
      - collection
      - role
    default: collection
  policy:
    description:
      - Whether downloads should be performed immediately, or lazy.
    type: str
    choices:
      - immediate
  collections:
    description:
      - List of Collection requirements.
      - Mutually exclusive with I(requirements_file).
    type: list
    elements: str
  requirements_file:
    description:
      - Content of a collection requirements file, for example to pin collection versions.
      - Compared verbatim, apart from surrounding whitespace.
      - Set to an empty string to remove the requirements.
      - Mutually exclusive with I(collections).
    type: str
    version_added: "0.5.0"
  sync_highest_versions:
    description:
      - Number of highest versions of each collection to sync.
      - Requires pulp_ansible 0.30 or later.
    type: int
    version_added: "0.5.0"
  auth_url:
    description:
      - The URL to receive a session token from, e.g. used with Automation Hub.
    type: str
  token:
    description:
      - The token key to use for authentication.
      - See U(https://docs.ansible.com/ansible/latest/user_guide/collections_using.html#configuring-the-ansible-galaxy-client) for more details.
    type: str
  sync_dependencies:
    description:
      - Sync dependencies for collections specified via requirements file.
    type: bool
  signed_only:
    description:
      - Sync only collections that have a signature.
    type: bool

extends_documentation_fragment:
  - pulp.squeezer.pulp.remote
  - pulp.squeezer.pulp.entity_state
  - pulp.squeezer.pulp
author:
  - Matthias Dellweg (@mdellweg)
"""

EXAMPLES = r"""
- name: Read list of ansible remotes from pulp api server
  pulp.squeezer.ansible_remote:
    pulp_url: https://pulp.example.org
    username: admin
    password: password
  register: remote_status
- name: Report pulp ansible remotes
  debug:
    var: remote_status

- name: Create a ansible role remote
  pulp.squeezer.ansible_remote:
    pulp_url: https://pulp.example.org
    username: admin
    password: password
    content_type: role
    name: new_ansible_remote
    url: "https://galaxy.ansible.com/api/v1/roles/?namespace__name=ansible"
    state: present

- name: Create a ansible collection remote
  pulp.squeezer.ansible_remote:
    pulp_url: https://pulp.example.org
    username: admin
    password: password
    content_type: collection
    name: new_ansible_collection_remote
    url: "https://galaxy-dev.ansible.com/"
    collections:
      - testing.ansible_testing_content
    state: present

- name: Create a ansible collection remote with pinned versions
  pulp.squeezer.ansible_remote:
    pulp_url: https://pulp.example.org
    username: admin
    password: password
    content_type: collection
    name: pinned_ansible_collection_remote
    url: "https://galaxy.ansible.com/"
    requirements_file: |
      collections:
        - name: community.general
          version: ">=9.0.0,<10.0.0"
    sync_highest_versions: 1
    state: present

- name: Delete a ansible remote
  pulp.squeezer.ansible_remote:
    pulp_url: https://pulp.example.org
    username: admin
    password: password
    name: new_ansible_remote
    state: absent
"""

RETURN = r"""
  remotes:
    description: List of ansible remotes
    type: list
    returned: when no name is given
  remote:
    description: Ansible remote details
    type: dict
    returned: when name is given
"""


import re
import traceback

from ansible_collections.pulp.squeezer.plugins.module_utils.pulp_glue import (
    PulpRemoteAnsibleModule,
    SqueezerException,
)

try:
    from pulp_glue.ansible.context import (
        PulpAnsibleCollectionRemoteContext as _PulpAnsibleCollectionRemoteContext,
    )
    from pulp_glue.ansible.context import PulpAnsibleRoleRemoteContext
    from pulp_glue.common.context import PluginRequirement, PulpRemoteContext

    class PulpAnsibleCollectionRemoteContext(_PulpAnsibleCollectionRemoteContext):
        # Pulp rejects an empty requirements_file, so "" must reach it as null.
        NULLABLES = _PulpAnsibleCollectionRemoteContext.NULLABLES | {"requirements_file"}

    PULP_GLUE_IMPORT_ERR = None
except ImportError:
    PULP_GLUE_IMPORT_ERR = traceback.format_exc()
    PulpRemoteContext = None


def collections_up(collections):
    # Fake yaml ...
    collection_list = "\n".join(("  - " + collection for collection in sorted(collections)))
    return "collections:\n" + collection_list


def collections_down(requirements_file):
    # Fake parse yaml; only a plain list of names, as collections_up writes, has one.
    lines = [
        line.strip()
        for line in requirements_file.split("\n")
        if line.strip() and "collections:" not in line
    ]
    if not all(re.fullmatch(r"- [^\s:]+", line) for line in lines):
        return None
    return sorted(line[2:] for line in lines)


class PulpAnsibleRemoteAnsibleModule(PulpRemoteAnsibleModule):
    def represent(self, entity):
        entity = super().represent(entity)
        if entity.get("requirements_file"):
            collections = collections_down(entity["requirements_file"])
            if collections is not None:
                entity["collections"] = collections
        return entity


def main():
    with PulpAnsibleRemoteAnsibleModule(
        context_class=PulpRemoteContext,
        import_errors=[("pulp-glue", PULP_GLUE_IMPORT_ERR)],
        argument_spec={
            "content_type": {"choices": ["collection", "role"], "default": "collection"},
            "policy": {"choices": ["immediate"]},
            "collections": {"type": "list", "elements": "str"},
            "requirements_file": {},
            "sync_highest_versions": {"type": "int"},
            "auth_url": {},
            "token": {"no_log": True},
            "sync_dependencies": {"type": "bool"},
            "signed_only": {"type": "bool"},
        },
        required_if=[("state", "present", ["name"]), ("state", "absent", ["name"])],
        mutually_exclusive=[("collections", "requirements_file")],
    ) as module:
        # We need to trick this thing into polymorphism here...
        if module.params["content_type"] == "collection":
            module.context = PulpAnsibleCollectionRemoteContext(module.pulp_ctx)
        else:
            module.context = PulpAnsibleRoleRemoteContext(module.pulp_ctx)
            for key in [
                "collections",
                "requirements_file",
                "sync_highest_versions",
                "auth_url",
                "token",
                "sync_dependencies",
                "signed_only",
            ]:
                if module.params[key] is not None:
                    raise SqueezerException(f"'{key}' can only be used with collection remotes.")

        natural_key = {"name": module.params["name"]}
        desired_attributes = {
            key: module.params[key]
            for key in [
                "auth_url",
                "token",
                "sync_dependencies",
                "signed_only",
                "requirements_file",
                "sync_highest_versions",
            ]
            if module.params[key] is not None
        }
        if module.params["collections"] is not None:
            desired_attributes["requirements_file"] = collections_up(module.params["collections"])
        if "requirements_file" in desired_attributes:
            # Pulp trims surrounding whitespace on save.
            desired_attributes["requirements_file"] = desired_attributes[
                "requirements_file"
            ].strip()
        if module.state == "present" and "sync_highest_versions" in desired_attributes:
            # Older servers ignore the field, which would never converge.
            module.pulp_ctx.needs_plugin(
                PluginRequirement("ansible", specifier=">=0.30.0", feature="sync_highest_versions")
            )
        module.process(natural_key, desired_attributes)


if __name__ == "__main__":
    main()
