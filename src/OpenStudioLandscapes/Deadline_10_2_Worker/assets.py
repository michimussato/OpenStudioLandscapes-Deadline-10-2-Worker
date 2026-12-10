# pylint: disable=line-too-long,invalid-name
import copy
import enum
import pathlib
import textwrap
import urllib.parse
from typing import Dict, Generator, List, Union

import yaml
from dagster import (
    AssetExecutionContext,
    AssetIn,
    AssetKey,
    AssetMaterialization,
    AssetsDefinition,
    MetadataValue,
    Output,
    asset,
)

# Override default ConfigParent
from OpenStudioLandscapes.Deadline_10_2.config.models import Config as ConfigParent
from OpenStudioLandscapes.Deadline_10_2.constants import (
    ASSET_HEADER as ASSET_HEADER_FEATURE_IN,
)
from OpenStudioLandscapes.engine.common_assets import (
    cmd,
    compose,
    docker_compose_graph,
    feature,
    feature_out,
    group_in,
    group_out,
)
from OpenStudioLandscapes.engine.config.models import ConfigEngine
from OpenStudioLandscapes.engine.constants import ASSET_HEADER_BASE
from OpenStudioLandscapes.engine.enums import (
    DockerComposePolicies,
)
from OpenStudioLandscapes.engine.utils import (
    get_docker_compose_names,
    get_relative_path_via_common_root,
)
from OpenStudioLandscapes.engine.utils.docker.compose_dicts import (
    get_network_dicts,
)

from OpenStudioLandscapes.Deadline_10_2_Worker.config import models
from OpenStudioLandscapes.Deadline_10_2_Worker.constants import (
    ASSET_HEADER,
    dist,
)

# https://github.com/yaml/pyyaml/issues/722#issuecomment-1969292770
yaml.SafeDumper.add_multi_representer(
    data_type=enum.Enum,
    representer=yaml.representer.SafeRepresenter.represent_str,
)

cmd: AssetsDefinition = cmd.get_feature__cmd(
    ASSET_HEADER=ASSET_HEADER,
)

CONFIG: AssetsDefinition = feature.get_feature__CONFIG(
    ASSET_HEADER=ASSET_HEADER,
    CONFIG_STR=models.CONFIG_STR,
    search_model_of_type=models.Config,
)

feature_in: AssetsDefinition = group_in.get_feature_in(
    ASSET_HEADER=ASSET_HEADER,
    ASSET_HEADER_BASE=ASSET_HEADER_BASE,
    ASSET_HEADER_FEATURE_IN=ASSET_HEADER_FEATURE_IN,
)

group_out: AssetsDefinition = group_out.get_group_out(
    ASSET_HEADER=ASSET_HEADER,
)


docker_compose_graph: AssetsDefinition = docker_compose_graph.get_docker_compose_graph(
    ASSET_HEADER=ASSET_HEADER,
)


compose: AssetsDefinition = compose.get_compose(
    ASSET_HEADER=ASSET_HEADER,
)

feature_out_v2: AssetsDefinition = feature_out.get_feature_out_v2(
    ASSET_HEADER=ASSET_HEADER,
)


# Produces
# - feature_in_parent
# - CONFIG_PARENT
# if ConfigParent is or type FeatureBaseModel
feature_in_parent: Union[AssetsDefinition, None] = group_in.get_feature_in_parent(
    ASSET_HEADER=ASSET_HEADER,
    config_parent=ConfigParent,
)


# Todo:
#  - [ ] Create dynamic yet persistent hostname so that we can use THE SAME
#        docker-compose file on an arbitrary number of hosts without conflicts
#        - https://forums.docker.com/t/change-hostname-of-an-existing-container/361/16
#          `docker inspect -f '{{ .State.Pid }}' deadline-10-2-worker-001`
#          `sudo nsenter --target 400453 --uts`
#          One line (enter ns): `sudo nsenter --target $(docker inspect -f '{{ .State.Pid }}' deadline-10-2-worker-001) --uts`
#          One line (run command): `sudo nsenter --target $(docker inspect -f '{{ .State.Pid }}' deadline-10-2-worker-001) --uts hostname "new-hostname"`
#          One line (run command): `sudo nsenter --target $(docker inspect -f '{{ .State.Pid }}' deadline-10-2-worker-001) --uts hostname "$(hostname)-new-hostname"`


@asset(
    **ASSET_HEADER,
    ins={
        "CONFIG": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG"]),
        ),
        "CONFIG_PARENT": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG_PARENT"]),
        ),
    },
)
def deadline_ini(
    context: AssetExecutionContext,
    CONFIG: models.Config,
    CONFIG_PARENT: ConfigParent,
    # Todo:
) -> Generator[Output[pathlib.Path] | AssetMaterialization, None, None]:

    env: Dict = CONFIG.env

    config_engine: ConfigEngine = CONFIG.config_engine

    # @formatter:off
    deadline_ini = textwrap.dedent("""\
        # {auto_generated}
        # {dagster_url}
        # Full Documentation
        # https://docs.thinkboxsoftware.com/products/deadline/10.2/1_User%20Manual/manual/client-config.html#client-config-conn-server-ref-label
        [Deadline]
        # For Remote
        ConnectionType=Remote
        ProxyRoot={rcs_runner_hostname}:{RCS_HTTP_PORT_HOST}
        ProxyRoot0={rcs_runner_hostname}:{RCS_HTTP_PORT_HOST}
        ###
        # #################################
        # # For Repository
        # ConnectionType=Repository
        # NetworkRoot=/opt/Thinkbox/DeadlineRepository10
        # NetworkRoot0=/opt/Thinkbox/DeadlineRepository10
        ###
        WebServiceHttpListenPort={WEBSERVICE_HTTP_PORT_HOST}
        WebServiceTlsListenPort=0
        WebServiceTlsServerCert=
        WebServiceTlsCaCert=
        WebServiceTlsAuth=False
        WebServiceClientSSLAuthentication=NotRequired
        HttpListenPort={RCS_HTTP_PORT_HOST}
        TlsListenPort=0
        LicenseMode=LicenseFree
        Region=
        LauncherListeningPort=17000
        LauncherServiceStartupDelay=60
        AutoConfigurationPort=17001
        SlaveStartupPort=17003
        LicenseForwarderListeningPort=17004
        SlaveDataRoot=
        NoGuiMode=false
        AutoUpdateOverride=false
        IncludeRCSInLauncherMenu=true
        DbSSLCertificate=
        AutoUpdateBlock=NotBlocked

        # Controlled by Docker
        LaunchRemoteConnectionServerAtStartup=false
        KeepRemoteConnectionServerRunning=false
        LaunchPulseAtStartup=false
        KeepPulseRunning=false
        LaunchBalancerAtStartup=false
        KeepBalancerRunning=false
        KeepWebServiceRunning=false
        KeepWorkerRunning=false
        RestartStalledSlave=false
        LaunchLicenseForwarderAtStartup=false
        KeepLicenseForwarderRunning=false
        LaunchSlaveAtStartup=false
        """).format(
        auto_generated=f"AUTO-GENERATED by Dagster Asset {'__'.join(context.asset_key.path)}",
        dagster_url=urllib.parse.quote(
            f"http://localhost:3000/asset-groups/{'%2F'.join(context.asset_key.path)}",
            safe=":/%",
        ),
        rcs_runner_hostname=".".join(
            ["deadline-rcs-runner-10-2", config_engine.openstudiolandscapes__domain_lan]
        ),
        RCS_HTTP_PORT_HOST=CONFIG_PARENT.deadline_10_2_RCS_HTTP_PORT_HOST,
        WEBSERVICE_HTTP_PORT_HOST=CONFIG_PARENT.deadline_10_2_WEBSERVICE_HTTP_PORT_HOST,
        # **env,
    )
    # @formatter:on

    deadline_client_ini = pathlib.Path(
        env["DOT_LANDSCAPES"],
        env.get("LANDSCAPE", "default"),
        f"{dist.name}",
        "configs",
        "Deadline10",
        "deadline.ini",
    ).expanduser()

    deadline_client_ini.parent.mkdir(parents=True, exist_ok=True)

    with open(deadline_client_ini, "w") as fw:
        fw.write(deadline_ini)

    yield Output(deadline_client_ini)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.path(deadline_client_ini),
            "deadline_ini": MetadataValue.md(f"```\n{deadline_ini}\n```"),
        },
    )


@asset(
    **ASSET_HEADER,
    ins={
        "CONFIG": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG"]),
        ),
        "CONFIG_PARENT": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG_PARENT"]),
        ),
        "build_docker_image_client": AssetIn(
            AssetKey(
                [*ASSET_HEADER_FEATURE_IN["key_prefix"], "build_docker_image_client"]
            ),
        ),
        "deadline_ini_10_2": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "deadline_ini"]),
        ),
        "deadline_command_compose_pulse_runner_10_2": AssetIn(
            AssetKey(
                [
                    *ASSET_HEADER["key_prefix"],
                    "deadline_command_compose_pulse_runner",
                ]
            ),
        ),
        "compose_networks_10_2": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "compose_networks"]),
        ),
    },
)
def compose_pulse_runner(
    context: AssetExecutionContext,
    CONFIG: models.Config,
    CONFIG_PARENT: ConfigParent,
    build_docker_image_client: Dict,  # pylint: disable=redefined-outer-name
    deadline_ini_10_2: pathlib.Path,  # pylint: disable=redefined-outer-name
    deadline_command_compose_pulse_runner_10_2: List,  # pylint: disable=redefined-outer-name
    compose_networks_10_2: Dict,  # pylint: disable=redefined-outer-name
) -> Generator[Output[Dict[str, Dict[str, Dict]]] | AssetMaterialization, None, None]:
    """ """

    env: Dict = CONFIG.env

    config_engine: ConfigEngine = CONFIG.config_engine

    service_name_base = "deadline-10-2-pulse-worker"

    docker_dict = {"services": {}}

    for i in range(CONFIG.deadline_10_2_worker_NUM_SERVICES):

        if CONFIG.deadline_10_2_worker_NUM_SERVICES == 1:
            # Ignore incrementation
            service_name = f"{service_name_base}"

        else:
            service_name = f"{service_name_base}-{str(i+1).zfill(CONFIG.deadline_10_2_worker_PADDING)}"

        container_name, _ = get_docker_compose_names(
            context=context,
            service_name=service_name,
            landscape_id=env.get("LANDSCAPE", "default"),
            domain_lan=config_engine.openstudiolandscapes__domain_lan,
        )
        # container_name = "--".join([service_name, env.get("LANDSCAPE", "default")])
        # host_name = ".".join([env["HOSTNAME_PULSE_RUNNER"] or service_name, env["OPENSTUDIOLANDSCAPES__DOMAIN_LAN"]])

        network_dict = {}
        ports_dict = {}

        if "networks" in compose_networks_10_2:
            network_dict = {
                "networks": list(compose_networks_10_2.get("networks", {}).keys())
            }
            ports_dict = {"ports": []}
        elif "network_mode" in compose_networks_10_2:
            network_dict = {"network_mode": compose_networks_10_2["network_mode"]}

        volumes_dict = {
            "volumes": [
                f"{deadline_ini_10_2.as_posix()}:/var/lib/Thinkbox/Deadline10/deadline.ini:ro",
                f"{CONFIG_PARENT.deadline_10_2_repository_install_destination_expanded.as_posix()}:/opt/Thinkbox/DeadlineRepository10",
            ]
        }

        # For portability, convert absolute volume paths to relative paths

        _volume_relative = []

        for v in volumes_dict["volumes"]:

            host, container = v.split(":", maxsplit=1)

            volume_dir_host_rel_path = get_relative_path_via_common_root(
                context=context,
                path_src=CONFIG.docker_compose_expanded,
                path_dst=pathlib.Path(host),
                path_common_root=pathlib.Path(env["DOT_LANDSCAPES"]),
            )

            _volume_relative.append(
                f"{volume_dir_host_rel_path.as_posix()}:{container}",
            )

        volumes_dict = {
            "volumes": list(
                {
                    *_volume_relative,
                    *config_engine.global_bind_volumes,
                    *CONFIG.local_bind_volumes,
                }
            )
        }

        service = {
            "container_name": container_name,
            # To have a unique, dynamic hostname, we simply must not
            # specify it.
            # https://forums.docker.com/t/docker-compose-set-container-name-and-hostname-dynamicaly/138259/2
            # "hostname": host_name,
            "domainname": config_engine.openstudiolandscapes__domain_lan,
            # https://docs.docker.com/reference/compose-file/services/#restart
            "restart": f"{DockerComposePolicies.RESTART_POLICY.ON_FAILURE.value}:3",
            # "image": "${DOT_OVERRIDES_REGISTRY_NAMESPACE:-docker.io/openstudiolandscapes}/%s:%s"
            # % (build["image_name"], build["image_tags"][0]),
            "image": "%s%s:%s"
            % (
                build_docker_image_client["image_prefixes"],
                build_docker_image_client["image_name"],
                build_docker_image_client["image_tags"][0],
            ),
            "environment": {
                "TZ": config_engine.tz,
                **config_engine.global_environment_variables,
                **CONFIG.local_environment_variables,
            },
            **copy.deepcopy(network_dict),
            **copy.deepcopy(volumes_dict),
            **copy.deepcopy(ports_dict),
            # # deadlinepulse does not have a -name flag
            # deadline_command_compose_pulse_runner_10_2.extend(
            #     [
            #         "-name",
            #         str(service_name)
            #     ]
            # )
            "command": deadline_command_compose_pulse_runner_10_2,
        }

        docker_dict["services"][service_name] = copy.deepcopy(service)

    docker_yaml = yaml.dump(docker_dict)

    yield Output(docker_dict)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.json(docker_dict),
            "docker_yaml": MetadataValue.md(f"```yaml\n{docker_yaml}\n```"),
        },
    )


@asset(
    **ASSET_HEADER,
    ins={
        "CONFIG": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG"]),
        ),
        "CONFIG_PARENT": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG_PARENT"]),
        ),
        "build_docker_image_client": AssetIn(
            AssetKey(
                [*ASSET_HEADER_FEATURE_IN["key_prefix"], "build_docker_image_client"]
            ),
        ),
        "deadline_ini_10_2": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "deadline_ini"]),
        ),
        "deadline_command_compose_worker_runner_10_2": AssetIn(
            AssetKey(
                [
                    *ASSET_HEADER["key_prefix"],
                    "deadline_command_compose_worker_runner",
                ]
            ),
        ),
        "compose_networks_10_2": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "compose_networks"]),
        ),
    },
)
def compose_worker_runner(
    context: AssetExecutionContext,
    CONFIG: models.Config,  # pylint: disable=redefined-outer-name
    CONFIG_PARENT: ConfigParent,  # pylint: disable=redefined-outer-name
    build_docker_image_client: Dict,  # pylint: disable=redefined-outer-name
    deadline_ini_10_2: pathlib.Path,  # pylint: disable=redefined-outer-name
    deadline_command_compose_worker_runner_10_2: List,  # pylint: disable=redefined-outer-name
    compose_networks_10_2: Dict,  # pylint: disable=redefined-outer-name
) -> Generator[Output[Dict[str, Dict[str, Dict]]] | AssetMaterialization, None, None]:
    """ """

    env: Dict = CONFIG.env

    config_engine: ConfigEngine = CONFIG.config_engine

    service_name_base = "deadline-10-2-worker"

    docker_dict = {"services": {}}

    for i in range(CONFIG.deadline_10_2_worker_NUM_SERVICES):

        if CONFIG.deadline_10_2_worker_NUM_SERVICES == 1:
            # Ignore incrementation
            service_name = f"{service_name_base}"

        else:
            service_name = f"{service_name_base}-{str(i+1).zfill(CONFIG.deadline_10_2_worker_PADDING)}"

        container_name, _ = get_docker_compose_names(
            context=context,
            service_name=service_name,
            landscape_id=env.get("LANDSCAPE", "default"),
            domain_lan=config_engine.openstudiolandscapes__domain_lan,
        )

        network_dict = {}
        ports_dict = {}

        if "networks" in compose_networks_10_2:
            network_dict = {
                "networks": list(compose_networks_10_2.get("networks", {}).keys())
            }
            ports_dict = {"ports": []}
        elif "network_mode" in compose_networks_10_2:
            network_dict = {"network_mode": compose_networks_10_2["network_mode"]}

        volumes_dict = {
            "volumes": [
                f"{deadline_ini_10_2.as_posix()}:/var/lib/Thinkbox/Deadline10/deadline.ini:ro",
                f"{CONFIG_PARENT.deadline_10_2_repository_install_destination_expanded.as_posix()}:/opt/Thinkbox/DeadlineRepository10",
            ]
        }

        # For portability, convert absolute volume paths to relative paths

        _volume_relative = []

        for v in volumes_dict["volumes"]:

            host, container = v.split(":", maxsplit=1)

            volume_dir_host_rel_path = get_relative_path_via_common_root(
                context=context,
                path_src=CONFIG.docker_compose_expanded,
                path_dst=pathlib.Path(host),
                path_common_root=pathlib.Path(env["DOT_LANDSCAPES"]),
            )

            _volume_relative.append(
                f"{volume_dir_host_rel_path.as_posix()}:{container}",
            )

        volumes_dict = {
            "volumes": list(
                {
                    *_volume_relative,
                    *config_engine.global_bind_volumes,
                    *CONFIG.local_bind_volumes,
                    # *config_engine.openstudiolandscapes__rez_config.REZ_PACKAGES_PATH_VOL if config_engine.openstudiolandscapes__rez_config.enable,
                }
            )
        }

        deadline_command_compose_worker_runner_10_2.extend(["-name", str(service_name)])

        service = {
            "container_name": container_name,
            # To have a unique, dynamic hostname, we simply must not
            # specify it.
            # https://forums.docker.com/t/docker-compose-set-container-name-and-hostname-dynamicaly/138259/2
            # https://shantanoo-desai.github.io/posts/technology/hostname-docker-container/
            # "hostname": host_name,
            # user: "${UID}:${GID}"
            # => map to user:user (1000:1000)
            # "user": "1000:1000",
            # with 1000:1000
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        | Exception on Startup: System.UnauthorizedAccessException: Access to the path '/Thinkbox/Deadline10' is denied.
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |  ---> System.IO.IOException: Permission denied
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    --- End of inner exception stack trace ---
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at System.IO.FileSystem.CreateDirectory(String fullPath)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at System.IO.Directory.CreateDirectory(String path)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.i(String dfu)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.CheckConfigFile(Boolean allUsers)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.GetIniFileSetting(String key, String defaultValue, Boolean errorOnNoConfig)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.DeadlinePythonRuntime.ResolvePythonVersion(DeadlineApplication application, String commandLineArgument)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at DeadlineSlave.DeadlineSlaveAppStartup.Main(String[] args)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        | Deadline Worker will now exit.
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        | Worker - Final cleanup
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        | Worker - Error setting Worker offline: Access to the path '/Thinkbox/Deadline10' is denied. (System.UnauthorizedAccessException)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at System.IO.FileSystem.CreateDirectory(String fullPath)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at System.IO.Directory.CreateDirectory(String path)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.i(String dfu)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.CheckConfigFile(Boolean allUsers)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.GetIniFileSetting(String key, String defaultValue, Boolean errorOnNoConfig)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Configuration.DeadlineConfig.GetRegion()
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Applications.DeadlineApplicationManager.a()
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Applications.DeadlineApplicationManager..ctor(DeadlineApplication applicationType, String region)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Slaves.SlaveManager..ctor()
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at Deadline.Slaves.SlaveManager.GetInstance()
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at DeadlineSlave.DeadlineSlaveApp.c()
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |    at DeadlineSlave.DeadlineSlaveApp.Exit(Int32 exitCode, String slaveConfigName, Boolean silent)
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        | ---------- Inner Stack Trace (System.IO.IOException) ----------
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        |
            # deadline-10-2-worker.2026-01-21_17-22-54__seasoned-jelly-wholesale-mixer        | Worker - Shutdown complete
            #
            # Todo
            #  - [ ] REALLY fix permission isssues
            "domainname": config_engine.openstudiolandscapes__domain_lan,
            "restart": DockerComposePolicies.RESTART_POLICY.ALWAYS.value,
            # "image": "${DOT_OVERRIDES_REGISTRY_NAMESPACE:-docker.io/openstudiolandscapes}/%s:%s"
            # % (build["image_name"], build["image_tags"][0]),
            "image": "%s%s:%s"
            % (
                build_docker_image_client["image_prefixes"],
                build_docker_image_client["image_name"],
                build_docker_image_client["image_tags"][0],
            ),
            "environment": {
                "TZ": config_engine.tz,
                **config_engine.global_environment_variables,
                **CONFIG.local_environment_variables,
                # **config_engine.openstudiolandscapes__rez_config.REZ_ENVIRONMENT if config_engine.openstudiolandscapes__rez_config.enable,
            },
            **copy.deepcopy(network_dict),
            **copy.deepcopy(ports_dict),
            **copy.deepcopy(volumes_dict),
            "command": deadline_command_compose_worker_runner_10_2,
            # privileged is required for now by:
            # - bwrap/bubblewrap
            "privileged": True,
        }

        docker_dict["services"][service_name] = copy.deepcopy(service)

    docker_yaml = yaml.dump(docker_dict)

    yield Output(docker_dict)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.json(docker_dict),
            "docker_yaml": MetadataValue.md(f"```yaml\n{docker_yaml}\n```"),
        },
    )


@asset(
    **ASSET_HEADER,
    ins={
        "CONFIG": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "CONFIG"]),
        ),
    },
)
def compose_networks(
    context: AssetExecutionContext,
    CONFIG: models.Config,  # pylint: disable=redefined-outer-name
) -> Generator[
    Output[Dict[str, Dict[str, Dict[str, str]]]] | AssetMaterialization, None, None
]:

    env: Dict = CONFIG.env

    compose_network_mode = DockerComposePolicies.NETWORK_MODE.HOST

    docker_dict = get_network_dicts(
        context=context,
        compose_network_mode=compose_network_mode,
        env=env,
    )

    docker_yaml = yaml.dump(docker_dict)

    yield Output(docker_dict)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.json(docker_dict),
            "docker_yaml": MetadataValue.md(f"```yaml\n{docker_yaml}\n```"),
        },
    )


@asset(
    **ASSET_HEADER,
    ins={
        "compose_worker_runner": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "compose_worker_runner"]),
        ),
        "compose_pulse_runner": AssetIn(
            AssetKey([*ASSET_HEADER["key_prefix"], "compose_pulse_runner"]),
        ),
    },
)
def compose_maps(
    context: AssetExecutionContext,
    **kwargs,  # pylint: disable=redefined-outer-name
) -> Generator[Output[List[Dict]] | AssetMaterialization, None, None]:

    ret = list(kwargs.values())

    yield Output(ret)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.json(ret),
        },
    )


@asset(
    **ASSET_HEADER,
    ins={
        "deadline_command_compose_worker_runner": AssetIn(
            AssetKey(
                [
                    *ASSET_HEADER_FEATURE_IN["key_prefix"],
                    "deadline_command_compose_worker_runner",
                ]
            ),
        ),
    },
)
def deadline_command_compose_worker_runner(
    context: AssetExecutionContext,
    deadline_command_compose_worker_runner: List,
) -> Generator[Output[List[str]] | AssetMaterialization, None, None]:

    yield Output(deadline_command_compose_worker_runner)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.json(
                deadline_command_compose_worker_runner
            ),
        },
    )


@asset(
    **ASSET_HEADER,
    ins={
        "deadline_command_compose_pulse_runner": AssetIn(
            AssetKey(
                [
                    *ASSET_HEADER_FEATURE_IN["key_prefix"],
                    "deadline_command_compose_pulse_runner",
                ]
            ),
        ),
    },
)
def deadline_command_compose_pulse_runner(
    context: AssetExecutionContext,
    deadline_command_compose_pulse_runner: List,  # pylint: disable=redefined-outer-name
) -> Generator[Output[List[str]] | AssetMaterialization, None, None]:

    yield Output(deadline_command_compose_pulse_runner)

    yield AssetMaterialization(
        asset_key=context.asset_key,
        metadata={
            "__".join(context.asset_key.path): MetadataValue.json(
                deadline_command_compose_pulse_runner
            ),
        },
    )
