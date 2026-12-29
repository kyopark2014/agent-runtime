#!/usr/bin/env python3
"""
Unified uninstallation script for youtube-advisor MCP.

Sequentially deletes: AgentCore runtime → ECR repository.
Shared IAM role/policy (BedrockAgentCoreMCPRoleForagent-runtime) is kept by
default — other iam_auth MCPs reuse it. Pass --delete-iam to remove them.

Mirrors resources created by installer.py.
"""

import argparse
import json
import os
import sys
import time

import boto3
from botocore.exceptions import ClientError

script_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(script_dir, "config.json")


def load_config():
    """Load config.json file."""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception as e:
        print(f"Failed to parse config.json file: {e}")
        print("Error: config.json file is required for uninstallation")
        return None

    return config


# ============================================================================
# Agent Runtime Deletion Functions
# ============================================================================


def delete_agent_runtime():
    """Delete AgentCore runtime and wait for deletion to complete."""
    print(f"\n{'=' * 60}")
    print("Deleting AgentCore runtime")
    print(f"{'=' * 60}")

    try:
        config = load_config()
        if not config:
            return False

        aws_region = config.get("region")
        project_name = config.get("projectName")
        agent_runtime_arn = config.get("agent_runtime_arn")

        if not all([aws_region, project_name]):
            print("Error: Missing required configuration in config.json")
            print("Required: region, projectName")
            return False

        # Naming matches installer: ECR={project}_{folder}, runtime={folder}
        current_folder_name = os.path.basename(script_dir)
        runtime_name = current_folder_name.lower().replace("-", "_")
        if config.get("agent_runtime_name"):
            runtime_name = config["agent_runtime_name"]

        # Also remove legacy prefixed name if present
        legacy_runtime_name = (
            f"{project_name.lower().replace('-', '_')}_{runtime_name}"
        )

        try:
            client = boto3.client("bedrock-agentcore-control", region_name=aws_region)
            deletion_requested = False
            actual_runtime_name = None

            if agent_runtime_arn:
                runtime_id = (
                    agent_runtime_arn.split("/")[-1]
                    if "/" in agent_runtime_arn
                    else None
                )

                if runtime_id:
                    try:
                        client.delete_agent_runtime(agentRuntimeId=runtime_id)
                        print(f"✓ Agent runtime deletion requested: {agent_runtime_arn}")
                        deletion_requested = True
                        try:
                            response = client.list_agent_runtimes()
                            for agent_runtime in response.get("agentRuntimes", []):
                                if agent_runtime["agentRuntimeId"] == runtime_id:
                                    actual_runtime_name = agent_runtime[
                                        "agentRuntimeName"
                                    ]
                                    break
                        except Exception:
                            actual_runtime_name = runtime_name
                    except ClientError as e:
                        if e.response["Error"]["Code"] == "ResourceNotFoundException":
                            print(
                                "Agent runtime not found (may already be deleted): "
                                f"{agent_runtime_arn}"
                            )
                        else:
                            print(f"Error deleting agent runtime: {e}")
                            return False

            if not deletion_requested:
                response = client.list_agent_runtimes()
                agent_runtimes = response.get("agentRuntimes", [])
                names_to_try = [runtime_name]
                if legacy_runtime_name != runtime_name:
                    names_to_try.append(legacy_runtime_name)

                for agent_runtime in agent_runtimes:
                    if agent_runtime["agentRuntimeName"] in names_to_try:
                        runtime_id = agent_runtime["agentRuntimeId"]
                        actual_runtime_name = agent_runtime["agentRuntimeName"]
                        try:
                            client.delete_agent_runtime(agentRuntimeId=runtime_id)
                            print(
                                "✓ Agent runtime deletion requested: "
                                f"{agent_runtime['agentRuntimeArn']}"
                            )
                            deletion_requested = True
                            break
                        except ClientError as e:
                            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                                print(
                                    "Agent runtime not found (may already be deleted): "
                                    f"{actual_runtime_name}"
                                )
                                return True
                            print(f"Error deleting agent runtime: {e}")
                            return False

                if not deletion_requested:
                    print(
                        f"Agent runtime {runtime_name} not found "
                        "(may already be deleted)"
                    )
                    return True

            if deletion_requested:
                name_to_check = actual_runtime_name or runtime_name
                return wait_for_runtime_deletion(config, name_to_check)
            return True

        except Exception as e:
            print(f"Error deleting agent runtime: {e}")
            return False

    except Exception as e:
        print(f"Error deleting agent runtime: {e}")
        return False


def wait_for_runtime_deletion(config, runtime_name, max_wait_time=600):
    """Wait for AgentCore runtime to be completely deleted (check every 10 seconds)."""
    aws_region = config.get("region")
    if not aws_region:
        print("Error: region not found in config.json")
        return False

    print(f"\nWaiting for AgentCore runtime '{runtime_name}' to be deleted...")
    print("Checking every 10 seconds...")

    client = boto3.client("bedrock-agentcore-control", region_name=aws_region)
    start_time = time.time()
    check_count = 0

    while True:
        check_count += 1
        elapsed_time = time.time() - start_time

        try:
            response = client.list_agent_runtimes()
            agent_runtimes = response.get("agentRuntimes", [])

            runtime_exists = any(
                ar["agentRuntimeName"] == runtime_name for ar in agent_runtimes
            )

            if not runtime_exists:
                print(
                    f"✓ AgentCore runtime '{runtime_name}' has been successfully deleted"
                )
                print(
                    f"  (Checked {check_count} times, "
                    f"elapsed time: {elapsed_time:.1f} seconds)"
                )
                return True

            if elapsed_time >= max_wait_time:
                print(
                    f"\nTimeout: AgentCore runtime '{runtime_name}' "
                    f"still exists after {max_wait_time} seconds"
                )
                print("  Please check manually or try again later")
                return False

            print(
                f"  [{check_count}] Runtime still exists, waiting 10 seconds... "
                f"(elapsed: {elapsed_time:.1f}s)"
            )
            time.sleep(10)

        except Exception as e:
            print(f"Error checking runtime status: {e}")
            return False


# ============================================================================
# ECR Repository Deletion Functions
# ============================================================================


def delete_ecr_repository():
    """Delete ECR repository and all images."""
    print(f"\n{'=' * 60}")
    print("Deleting ECR repository")
    print(f"{'=' * 60}")

    try:
        config = load_config()
        if not config:
            return False

        aws_region = config.get("region")
        project_name = config.get("projectName")
        ecr_repository = config.get("ecr_repository")

        if not all([aws_region, project_name]):
            print("Error: Missing required configuration in config.json")
            print("Required: region, projectName")
            return False

        if not ecr_repository:
            current_folder_name = os.path.basename(script_dir)
            ecr_repository = f"{project_name}_{current_folder_name}"

        print(f"Repository name: {ecr_repository}")

        try:
            ecr_client = boto3.client("ecr", region_name=aws_region)

            try:
                ecr_client.describe_repositories(repositoryNames=[ecr_repository])
            except ClientError as e:
                if e.response["Error"]["Code"] == "RepositoryNotFoundException":
                    print(
                        f"ECR repository {ecr_repository} not found "
                        "(may already be deleted)"
                    )
                    return True
                print(f"Error checking repository: {e}")
                return False

            try:
                response = ecr_client.list_images(repositoryName=ecr_repository)
                image_ids = response.get("imageIds", [])

                if image_ids:
                    print(f"Found {len(image_ids)} images in repository. Deleting...")
                    ecr_client.batch_delete_image(
                        repositoryName=ecr_repository,
                        imageIds=image_ids,
                    )
                    print(f"✓ Deleted {len(image_ids)} images from repository")
                else:
                    print("No images found in repository")
            except ClientError as e:
                if e.response["Error"]["Code"] != "RepositoryNotFoundException":
                    print(f"Warning: Error deleting images: {e}")

            try:
                ecr_client.delete_repository(
                    repositoryName=ecr_repository,
                    force=True,
                )
                print(f"✓ ECR repository deleted: {ecr_repository}")
                return True
            except ClientError as e:
                if e.response["Error"]["Code"] == "RepositoryNotFoundException":
                    print(
                        f"ECR repository {ecr_repository} not found "
                        "(may already be deleted)"
                    )
                    return True
                print(f"Error deleting repository: {e}")
                return False

        except Exception as e:
            print(f"Error deleting ECR repository: {e}")
            return False

    except Exception as e:
        print(f"Error deleting ECR repository: {e}")
        return False


# ============================================================================
# IAM Role and Policy Deletion Functions (optional --delete-iam)
# ============================================================================


def detach_policy_from_role(role_name, policy_arn):
    """Detach policy from IAM role."""
    try:
        iam_client = boto3.client("iam")
        iam_client.detach_role_policy(RoleName=role_name, PolicyArn=policy_arn)
        print(f"✓ Policy detached successfully: {policy_arn}")
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchEntity":
            print(f"Policy not attached to role (may already be detached): {policy_arn}")
            return True
        print(f"Policy detachment failed: {e}")
        return False
    except Exception as e:
        print(f"Policy detachment failed: {e}")
        return False


def delete_iam_role(config):
    """Delete IAM role."""
    project_name = config.get("projectName", "agentcore")
    role_name = f"BedrockAgentCoreMCPRoleFor{project_name}"

    try:
        iam_client = boto3.client("iam")

        try:
            existing_role = iam_client.get_role(RoleName=role_name)
            role_arn = existing_role["Role"]["Arn"]

            attached_policies = iam_client.list_attached_role_policies(
                RoleName=role_name
            )
            for policy in attached_policies.get("AttachedPolicies", []):
                detach_policy_from_role(role_name, policy["PolicyArn"])

            inline_policies = iam_client.list_role_policies(RoleName=role_name)
            for policy_name in inline_policies.get("PolicyNames", []):
                try:
                    iam_client.delete_role_policy(
                        RoleName=role_name, PolicyName=policy_name
                    )
                    print(f"✓ Deleted inline policy: {policy_name}")
                except Exception as e:
                    print(f"Warning: Failed to delete inline policy {policy_name}: {e}")

            iam_client.delete_role(RoleName=role_name)
            print(f"✓ IAM role deleted: {role_arn}")
            return True

        except iam_client.exceptions.NoSuchEntityException:
            print(f"IAM role {role_name} not found (may already be deleted)")
            return True

    except Exception as e:
        print(f"Role deletion failed: {e}")
        return False


def delete_iam_policy(config):
    """Delete IAM policy and all versions."""
    account_id = config.get("accountId")
    project_name = config.get("projectName", "agentcore")
    policy_name = f"BedrockAgentCoreMCPRoleFor{project_name}"
    policy_arn = f"arn:aws:iam::{account_id}:policy/{policy_name}"

    try:
        iam_client = boto3.client("iam")

        try:
            iam_client.get_policy(PolicyArn=policy_arn)

            versions_response = iam_client.list_policy_versions(PolicyArn=policy_arn)
            versions = versions_response["Versions"]

            for version in versions:
                if not version["IsDefaultVersion"]:
                    try:
                        iam_client.delete_policy_version(
                            PolicyArn=policy_arn,
                            VersionId=version["VersionId"],
                        )
                        print(f"✓ Deleted policy version: {version['VersionId']}")
                    except Exception as e:
                        print(
                            "Warning: Failed to delete policy version "
                            f"{version['VersionId']}: {e}"
                        )

            iam_client.delete_policy(PolicyArn=policy_arn)
            print(f"✓ IAM policy deleted: {policy_arn}")
            return True

        except iam_client.exceptions.NoSuchEntityException:
            print(f"IAM policy {policy_name} not found (may already be deleted)")
            return True

    except Exception as e:
        print(f"Policy deletion failed: {e}")
        return False


def delete_iam_resources():
    """Delete IAM role and policy."""
    print(f"\n{'=' * 60}")
    print("Deleting IAM role and policy")
    print(f"{'=' * 60}")

    try:
        config = load_config()
        if not config:
            return False

        if not config.get("accountId"):
            print("Error: accountId not found in config.json")
            return False

        print("\n1. Deleting IAM role...")
        if not delete_iam_role(config):
            print("Warning: Failed to delete IAM role")

        print("\n2. Deleting IAM policy...")
        if not delete_iam_policy(config):
            print("Warning: Failed to delete IAM policy")

        print("\n✓ IAM resources deletion completed")
        return True

    except Exception as e:
        print(f"Error deleting IAM resources: {e}")
        return False


# ============================================================================
# Main Function
# ============================================================================


def clear_config_keys() -> None:
    """Clear deploy keys written by installer.py (keep region/project/account)."""
    if not os.path.isfile(config_path):
        return
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            local = json.load(f)
        if not isinstance(local, dict):
            return
        for key in (
            "agent_runtime_arn",
            "agent_runtime_name",
            "agent_runtime_role",
            "latest_image_tag",
            "ecr_repository",
            "mcp_url",
            "youtube_advisor_mcp_url",
        ):
            # Keep shared role ARN unless --delete-iam cleared the role;
            # still drop runtime/ECR keys always.
            if key == "agent_runtime_role":
                continue
            local.pop(key, None)
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(local, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"✓ Cleared MCP deploy keys from {config_path}")
    except Exception as e:
        print(f"Warning: failed to clean config: {e}")


def clear_iam_config_key() -> None:
    if not os.path.isfile(config_path):
        return
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            local = json.load(f)
        if not isinstance(local, dict):
            return
        if "agent_runtime_role" in local:
            local.pop("agent_runtime_role", None)
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(local, f, indent=2, ensure_ascii=False)
                f.write("\n")
            print("✓ Cleared agent_runtime_role from config.json")
    except Exception as e:
        print(f"Warning: failed to clear agent_runtime_role: {e}")


def main():
    """Main function: Execute the entire uninstallation process."""
    parser = argparse.ArgumentParser(
        description="youtube-advisor MCP AgentCore Uninstaller"
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation prompt and proceed with deletion",
    )
    parser.add_argument(
        "--delete-iam",
        action="store_true",
        help=(
            "Also delete shared BedrockAgentCoreMCPRoleFor{project} "
            "(breaks sibling MCPs)"
        ),
    )
    args = parser.parse_args()

    os.chdir(script_dir)

    print("\n" + "=" * 60)
    print("YouTube Advisor MCP — AgentCore Runtime Uninstallation")
    print("=" * 60)

    config = load_config()
    if not config:
        print("\nError: Cannot proceed without config.json")
        sys.exit(1)

    print("Configuration file loaded successfully")
    print(f"  - Project Name: {config.get('projectName')}")
    print(f"  - Region: {config.get('region')}")
    print(f"  - Account ID: {config.get('accountId')}")
    print(
        f"  - Runtime: {config.get('agent_runtime_name') or 'youtube_advisor'}"
    )
    print(
        f"  - ECR: {config.get('ecr_repository') or 'agent-runtime_youtube-advisor'}"
    )

    if not args.yes:
        print("\n" + "=" * 60)
        print(
            "WARNING: This will delete youtube-advisor MCP runtime and ECR repository"
        )
        if args.delete_iam:
            print("         AND shared IAM role/policy (--delete-iam)")
        print("=" * 60)
        response = input("\nAre you sure you want to continue? (yes/no): ")
        if response.lower() != "yes":
            print("Uninstallation cancelled.")
            sys.exit(0)

    steps = [
        ("Deleting AgentCore runtime", delete_agent_runtime),
        ("Deleting ECR repository", delete_ecr_repository),
    ]
    if args.delete_iam:
        steps.append(("Deleting IAM role and policy", delete_iam_resources))
    else:
        print(
            "\nNote: shared IAM role/policy kept "
            "(use --delete-iam to remove BedrockAgentCoreMCPRoleFor…)."
        )

    for step_name, step_func in steps:
        if not step_func():
            print(f"\nWarning: Error occurred in step '{step_name}'.")
            print("   Continuing with remaining steps...")

    clear_config_keys()
    if args.delete_iam:
        clear_iam_config_key()

    print("\n" + "=" * 60)
    print("Uninstallation process completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()
