# Copyright 1999 - 2026. WebPros International GmbH. All rights reserved.

import typing
from functools import partial

from pleskdistup.common import action, leapp_configs, files, log, mariadb, rpm
from pleskdistup.actions.packages import RemoveReplacePackages
from .common import get_adapted_repository


MARIADB_VERSION_ON_ALMA = mariadb.MariaDBVersion("10.3.39")
KNOWN_MARIADB_REPO_FILES = [
    "mariadb.repo",
    "mariadb10.repo",
    "cl-mysql.repo"
]
MARIADB_PACKMAP: typing.Dict[str, str] = {
    "MariaDB-client": '',
    "MariaDB-client-compat": '',
    "MariaDB-compat": '',
    "MariaDB-common": '',
    "MariaDB-server": '',
    "MariaDB-server-compat": '',
    "MariaDB-shared:": ''
}


def _find_mariadb_repo_files() -> typing.List[str]:
    return files.find_files_case_insensitive("/etc/yum.repos.d", KNOWN_MARIADB_REPO_FILES)


def _is_governor_mariadb_installed() -> bool:
    if not mariadb.is_mariadb_installed() and not mariadb.is_mysql_installed():
        return False

    repofiles = _find_mariadb_repo_files()
    for repofile in repofiles:
        for repo in rpm.extract_repodata(repofile):
            if repo.url and "repo.cloudlinux.com" in repo.url and ("cl-mariadb" in repo.url or "cl-mysql" in repo.url):
                return True

    return False


class UpdateModernMariadb(RemoveReplacePackages):
    def __init__(self) -> None:
        super().__init__(
            {"perl-DBD-MySQL": "perl-DBD-MariaDB"},
            "/usr/local/psa/var/cloudlinux8to9/dist-upgrader-mariadb.list",
            "update modern MariaDB")

    def _is_required(self) -> bool:
        return (
            mariadb.is_mariadb_installed()
            and mariadb.get_installed_mariadb_version() > MARIADB_VERSION_ON_ALMA
            and not _is_governor_mariadb_installed()
        )

    def _prepare_action(self) -> action.ActionResult:
        repofiles = _find_mariadb_repo_files()
        if len(repofiles) == 0:
            raise Exception("Mariadb installed from unknown repository."
                            "Please check the '{}' file is present".format(
                                "/etc/yum.repos.d/mariadb.repo"))

        log.debug("Add MariaDB repository files '{}' mapping into leapp vendor directory".format(repofiles[0]))
        for repofile in repofiles:
            leapp_configs.create_leapp_vendor_repository_adoption(
                repofile,
                do_adapt_repository=partial(get_adapted_repository, keep_id=False),
                distro="cloudlinux", source_major_version="8", target_major_version="9",
            )

        return super()._prepare_action()

    def _post_action(self) -> action.ActionResult:
        repofiles = _find_mariadb_repo_files()
        if len(repofiles) == 0:
            return action.ActionResult()

        for repofile in repofiles:
            leapp_configs.adopt_repositories(
                repofile,
                do_adapt_repository=partial(get_adapted_repository, keep_id=True))

        return super()._post_action()

    def estimate_prepare_time(self) -> int:
        return 30

    def estimate_post_time(self) -> int:
        return 60


# Inherited from cloudlinux7to8, where 10.2 was the oldest Governor MariaDB with
# a cl-MariaDB module on the target. The CloudLinux 9 Governor stream coverage
# (leapp's MODULE_STREAMS spans mariadb55..mariadb1104) has not been narrowed
# down yet, so this stays the 7->8 floor until a conversion proves otherwise.
FIRST_SUPPORTED_GOVERNOR_MARIADB_VERSION = mariadb.MariaDBVersion("10.2.44")


class AssertMinGovernorMariadbVersion(action.CheckAction):
    minimal_version: mariadb.MariaDBVersion

    def __init__(self, version: mariadb.MariaDBVersion) -> None:
        self.name = "check minimum governor mariadb version"
        self.minimal_version = version
        self.description = f"""The installed version of MariaDB is incompatible with the conversion process. To proceed, update MariaDB using Governor to version {str(self.minimal_version)!r} or later.
\tBefore running the commands below, make sure to back up your databases:
\t- `/usr/share/lve/dbgovernor/mysqlgovernor.py --mysql-version=mariadb{self.minimal_version.major}{self.minimal_version.minor}`
\t- `/usr/share/lve/dbgovernor/mysqlgovernor.py --install`
"""

    def _do_check(self) -> bool:
        if not mariadb.is_mariadb_installed() or not _is_governor_mariadb_installed():
            return True

        return mariadb.get_installed_mariadb_version() >= self.minimal_version


class AssertGovernorMysqlNotInstalled(action.CheckAction):
    minimal_version: mariadb.MariaDBVersion

    def __init__(self, version: mariadb.MariaDBVersion) -> None:
        self.name = "check governor mysql is not installed"
        self.minimal_version = version
        self.description = f"""MySQL installed by Governor is not compatible with the conversion process. To continue, use Governor to update MariaDB to at least version {str(self.minimal_version)!r}.
\tBefore running the commands below, make sure to back up your databases:
\t- `/usr/share/lve/dbgovernor/mysqlgovernor.py --mysql-version=mariadb{self.minimal_version.major}{self.minimal_version.minor}`
\t- `/usr/share/lve/dbgovernor/mysqlgovernor.py --install`
"""

    def _do_check(self) -> bool:
        return not mariadb.is_mysql_installed() or not _is_governor_mariadb_installed()
