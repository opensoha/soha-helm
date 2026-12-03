"""Focused network-relay render checks; no cluster or secret material."""
import unittest

from test_outpost_render import render


def relay_values(enable_udp=False):
    return {
        "image": {"repository": "example/core", "tag": "candidate"},
        "networkRuntime": {
            "relay": {
                "enabled": True,
                "replicaCount": 2,
                "image": {
                    "repository": "ghcr.io/opensoha/soha-network-relay",
                    "tag": "candidate",
                    "pullPolicy": "IfNotPresent",
                },
                "listen": {
                    "tlsTcpPort": 8443,
                    "udpPort": 3478,
                    "enableUdp": enable_udp,
                    "healthPort": 8081,
                },
                "tls": {"existingSecret": "relay-tls", "certKey": "tls.crt", "keyKey": "tls.key"},
                "ticketVerifier": {
                    "existingSecret": "relay-tickets",
                    "publicKeyKey": "ticket-public.pem",
                },
                "rateLimit": {
                    "maxPacketsPerSecond": 20000,
                    "maxBytesPerSecond": 104857600,
                    "maxPairs": 4096,
                },
                "service": {
                    "type": "ClusterIP",
                    "tlsTcpPort": 8443,
                    "udpPort": 3478,
                    "annotations": {},
                },
                "podAnnotations": {},
                "nodeSelector": {},
                "tolerations": [],
                "affinity": {},
                "resources": {},
            }
        },
    }


def documents(output):
    return output.split("\n---\n")


def by_kind(output, kind):
    for document in documents(output):
        if "# Source: soha/templates/network-relay.yaml" not in document:
            continue
        if f"kind: {kind}\n" in document:
            return document
    raise AssertionError(f"missing network-relay {kind}")


class NetworkRelayRender(unittest.TestCase):
    def test_disabled_by_default_renders_nothing(self):
        result = render("soha", {})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("network-relay", result.stdout)
        self.assertNotIn("soha-network-relay", result.stdout)

    def test_enabled_renders_tls_deployment_and_service(self):
        result = render("soha", relay_values())
        self.assertEqual(result.returncode, 0, result.stderr)
        deployment = by_kind(result.stdout, "Deployment")
        service = by_kind(result.stdout, "Service")

        self.assertIn("name: soha-network-relay", deployment)
        self.assertIn("app.kubernetes.io/component: network-relay", deployment)
        self.assertIn('image: "ghcr.io/opensoha/soha-network-relay:candidate"', deployment)
        self.assertIn("containerPort: 8443", deployment)
        self.assertIn("containerPort: 8081", deployment)
        self.assertNotIn("containerPort: 3478", deployment)
        self.assertNotIn("protocol: UDP", deployment)
        self.assertNotIn("protocol: UDP", service)

        for mount in ("/run/secrets/soha-network-relay-tls", "/run/secrets/soha-network-relay-ticket"):
            self.assertIn(f"mountPath: {mount}\n              readOnly: true", deployment)
        for secret in ('secretName: "relay-tls"', 'secretName: "relay-tickets"',
                       'key: "tls.crt"', 'key: "tls.key"', 'key: "ticket-public.pem"',
                       "defaultMode: 0440"):
            self.assertIn(secret, deployment)
        self.assertIn("SOHA_NETWORK_RELAY_TICKET_PUBLIC_KEY_FILE", deployment)
        self.assertNotIn("readOnly: false", deployment)

        for setting in ("runAsNonRoot: true", "allowPrivilegeEscalation: false",
                        "readOnlyRootFilesystem: true", "drop:\n                - ALL"):
            self.assertIn(setting, deployment)
        self.assertEqual(deployment.count("path: /healthz"), 2)
        self.assertIn("livenessProbe:", deployment)
        self.assertIn("readinessProbe:", deployment)

        self.assertIn("port: 8443", service)
        self.assertIn("targetPort: tls-tcp", service)
        self.assertIn("type: ClusterIP", service)
        checksum = [line for line in deployment.splitlines() if "checksum/config:" in line]
        self.assertEqual(len(checksum), 1)
        self.assertRegex(checksum[0], r'"[0-9a-f]{64}"')

    def test_enabled_udp_renders_udp_ports(self):
        result = render("soha", relay_values(enable_udp=True))
        self.assertEqual(result.returncode, 0, result.stderr)
        deployment = by_kind(result.stdout, "Deployment")
        service = by_kind(result.stdout, "Service")
        self.assertIn("- name: udp\n              containerPort: 3478\n              protocol: UDP", deployment)
        self.assertIn("- name: udp\n      port: 3478\n      targetPort: udp\n      protocol: UDP", service)
        self.assertIn("SOHA_NETWORK_RELAY_LISTEN_UDP", deployment)

    def test_missing_secret_references_fail_cleanly(self):
        for field, message in (
            (("tls", "existingSecret"), "networkRuntime.relay.tls.existingSecret is required"),
            (("ticketVerifier", "existingSecret"),
             "networkRuntime.relay.ticketVerifier.existingSecret is required"),
        ):
            with self.subTest(field=field):
                values = relay_values()
                values["networkRuntime"]["relay"][field[0]][field[1]] = ""
                result = render("soha", values)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
