"""Focused endpoint-onboarding render checks; no cluster or secret material."""
import copy
import unittest

from test_outpost_render import render


def onboarding_values():
    return {
        "image": {"repository": "example/core", "tag": "candidate"},
        "networkRuntime": {
            "enabled": True,
            "existingTLSSecret": "network-runtime-tls",
            "endpointOnboarding": {
                "enabled": True,
                "existingIssuerSecret": "endpoint-issuer",
                "existingStatusSecret": "endpoint-status",
                "controlURL": "https://network-control.control.svc:8082",
                "controlServerName": "network-control.control.svc",
                "ingestURL": "https://soha-ingest.control.svc:8083",
                "ingestServerName": "soha-ingest.control.svc",
            },
        },
    }


def documents(output):
    return output.split("\n---\n")


def by_source(output, source, component=None):
    for document in documents(output):
        if f"# Source: soha/templates/{source}" not in document:
            continue
        if component and (f"app.kubernetes.io/component: {component}\n" not in document
                          or "kind: Deployment\n" not in document):
            continue
        return document
    raise AssertionError(f"missing {source} {component or ''}")


class EndpointOnboardingRender(unittest.TestCase):
    def test_disabled_keeps_existing_rendering(self):
        default = render("soha", {})
        self.assertEqual(default.returncode, 0, default.stderr)
        for absent in ("SOHA_ENDPOINT_ONBOARDING", "endpoint-issuer", "endpoint-status",
                       "/run/soha-endpoint-status", "control-client-ca.crt", "ingest-client-ca.crt"):
            self.assertNotIn(absent, default.stdout)

        values = onboarding_values()
        values["networkRuntime"]["endpointOnboarding"].update(enabled=False, existingStatusSecret="")
        result = render("soha", values)
        self.assertEqual(result.returncode, 0, result.stderr)
        for absent in ("SOHA_ENDPOINT_ONBOARDING", "endpoint-issuer", "endpoint-status",
                       "control-client-ca.crt", "ingest-client-ca.crt"):
            self.assertNotIn(absent, result.stdout)
        for component in ("network-control", "network-ingest"):
            runtime = by_source(result.stdout, "network-runtime.yaml", component)
            self.assertIn("- key: client-ca.crt\n                path: client-ca.crt", runtime)

    def test_ingest_status_can_roll_out_before_signing(self):
        values = onboarding_values()
        values["networkRuntime"]["endpointOnboarding"].update(enabled=False, existingIssuerSecret="")
        result = render("soha", values)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("SOHA_ENDPOINT_ONBOARDING_", result.stdout)
        self.assertNotIn("endpoint-issuer", result.stdout)
        ingest = by_source(result.stdout, "network-runtime.yaml", "network-ingest")
        self.assertIn("SOHA_INGEST_ENDPOINT_STATUS_DSN_FILE", ingest)
        self.assertIn('secretName: "endpoint-status"', ingest)
        self.assertIn("- key: ingest-client-ca.crt", ingest)
        control = by_source(result.stdout, "network-runtime.yaml", "network-control")
        self.assertIn("- key: client-ca.crt", control)
        self.assertNotIn("endpoint-status", control)

    def test_ingest_status_mounts_existing_postgres_ca(self):
        values = onboarding_values()
        values["postgres"] = {"existingCASecret": "external-postgres-ca", "caKey": "private-root.pem"}
        values["networkRuntime"]["endpointOnboarding"].update(enabled=False, existingIssuerSecret="")
        for status_secret in ("endpoint-status", ""):
            with self.subTest(status_secret=status_secret):
                values["networkRuntime"]["endpointOnboarding"]["existingStatusSecret"] = status_secret
                result = render("soha", values)
                self.assertEqual(result.returncode, 0, result.stderr)
                ingest = by_source(result.stdout, "network-runtime.yaml", "network-ingest")
                for ca_setting in ("name: PGSSLROOTCERT\n              value: /run/soha-postgres/ca.crt",
                                   "mountPath: /run/soha-postgres\n              readOnly: true",
                                   'secretName: "external-postgres-ca"',
                                   'items: [{key: "private-root.pem", path: ca.crt}]'):
                    if status_secret:
                        self.assertIn(ca_setting, ingest)
                    else:
                        self.assertNotIn(ca_setting, ingest)

    def test_enabled_secret_segregation_and_private_mounts(self):
        result = render("soha", onboarding_values())
        self.assertEqual(result.returncode, 0, result.stderr)
        core = by_source(result.stdout, "app-deployment.yaml")
        control = by_source(result.stdout, "network-runtime.yaml", "network-control")
        ingest = by_source(result.stdout, "network-runtime.yaml", "network-ingest")

        for document in (core, control):
            self.assertIn('secretName: "endpoint-issuer"', document)
            for key in ("ca.crt", "ca.key", "control-ca.crt", "ingest-ca.crt"):
                self.assertIn(f"- key: {key}\n                path: {key}", document)
            for env in ("SOHA_ENDPOINT_ONBOARDING_CA_FILE", "SOHA_ENDPOINT_ONBOARDING_KEY_FILE",
                        "SOHA_ENDPOINT_ONBOARDING_CONTROL_URL",
                        "SOHA_ENDPOINT_ONBOARDING_CONTROL_SERVER_NAME",
                        "SOHA_ENDPOINT_ONBOARDING_CONTROL_SERVER_CA_FILE",
                        "SOHA_ENDPOINT_ONBOARDING_INGEST_URL",
                        "SOHA_ENDPOINT_ONBOARDING_INGEST_SERVER_NAME",
                        "SOHA_ENDPOINT_ONBOARDING_INGEST_SERVER_CA_FILE"):
                self.assertIn(env, document)
            self.assertIn("mountPath: /run/soha-endpoint-issuer", document)
            self.assertIn("mountPath: /private\n", document)
            self.assertIn("chmod 0700 /private/endpoint-issuer", document)
            self.assertIn('chmod 0600 "/private/endpoint-issuer/$key"', document)
            self.assertIn("readOnlyRootFilesystem: true", document)
            self.assertNotIn("endpoint-status", document)
            self.assertNotIn("SOHA_INGEST_ENDPOINT_STATUS_DSN_FILE", document)

        self.assertIn("- key: control-client-ca.crt\n                path: client-ca.crt", control)
        self.assertNotIn("ingest-client-ca.crt", control)

        self.assertIn('secretName: "endpoint-status"', ingest)
        self.assertIn("- key: dsn\n                path: dsn", ingest)
        self.assertIn("SOHA_INGEST_ENDPOINT_STATUS_DSN_FILE", ingest)
        self.assertIn("value: /run/soha-endpoint-status/dsn", ingest)
        self.assertIn("mountPath: /run/soha-endpoint-status", ingest)
        self.assertIn("chmod 0600 /private/endpoint-status/dsn", ingest)
        self.assertIn("- key: ingest-client-ca.crt\n                path: client-ca.crt", ingest)
        self.assertNotIn("control-client-ca.crt", ingest)
        for absent in ("endpoint-issuer", "SOHA_ENDPOINT_ONBOARDING", "ca.key"):
            self.assertNotIn(absent, ingest)

        self.assertEqual(result.stdout.count('secretName: "endpoint-issuer"'), 2)
        self.assertEqual(result.stdout.count('secretName: "endpoint-status"'), 1)

    def test_required_values_fail(self):
        mutations = [
            lambda v: v["networkRuntime"].update(enabled=False),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(existingIssuerSecret=""),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(existingStatusSecret=""),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(controlURL=""),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(controlServerName=""),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(ingestURL=""),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(ingestServerName=""),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(controlURL="http://control.example:8082"),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(ingestURL="http://ingest.example:8083"),
            lambda v: v["networkRuntime"]["endpointOnboarding"].update(controlURL="https://control example"),
        ]
        for mutate in mutations:
            values = copy.deepcopy(onboarding_values())
            mutate(values)
            result = render("soha", values)
            self.assertNotEqual(result.returncode, 0, str(values))


if __name__ == "__main__":
    unittest.main()
