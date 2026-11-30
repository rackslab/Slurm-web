# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

from unittest.mock import patch

from rfl.authentication.errors import LDAPAuthenticationError
from rfl.authentication.user import AuthenticatedUser

from ..lib.gateway import TestGatewayBase


class TestGatewayUsers(TestGatewayBase):
    @patch("rfl.authentication.ldap.LDAPAuthentifier")
    def test_users(self, mock_ldap_cls):
        self.setup_app(conf_overrides={"ldap": True})
        mock_ldap_cls.return_value.users.return_value = [
            AuthenticatedUser(login="alice", fullname="Alice User", groups=[]),
            AuthenticatedUser(login="bob", fullname="Bob User", groups=[]),
        ]
        response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json,
            [
                {"login": "alice", "fullname": "Alice User"},
                {"login": "bob", "fullname": "Bob User"},
            ],
        )
        mock_ldap_cls.return_value.users.assert_called_once_with()

    def test_users_authentication_disabled(self):
        self.setup_app()
        with self.assertLogs("slurmweb", level="WARNING") as cm:
            response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 501)
        self.assertEqual(
            response.json,
            {
                "code": 501,
                "description": (
                    "Unable to retrieve users when authentication is disabled"
                ),
                "name": "Not Implemented",
            },
        )
        self.assertEqual(
            cm.output,
            [
                "WARNING:slurmweb.views.gateway:Unable to retrieve users when "
                "authentication is disabled"
            ],
        )

    @patch("rfl.authentication.ldap.LDAPAuthentifier")
    def test_users_ldap_error(self, mock_ldap_cls):
        self.setup_app(conf_overrides={"ldap": True})
        mock_ldap_cls.return_value.users.side_effect = LDAPAuthenticationError(
            "LDAP server size limit exceeded on users search in base "
            "ou=people,dc=corp,dc=org, the server size limit for paged results "
            "must be raised"
        )
        with self.assertLogs("slurmweb", level="WARNING") as cm:
            response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 500)
        expected = (
            "Unable to retrieve users: LDAP server size limit exceeded on users "
            "search in base ou=people,dc=corp,dc=org, the server size limit for "
            "paged results must be raised"
        )
        self.assertEqual(
            response.json,
            {
                "code": 500,
                "description": expected,
                "name": "Internal Server Error",
            },
        )
        self.assertEqual(cm.output, [f"WARNING:slurmweb.views.gateway:{expected}"])
