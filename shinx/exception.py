# SPDX-FileCopyrightText: Portions Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0


class ShinxException(Exception):
    """Base class for all  shinx exceptions"""


class APIKeyMissingError(ShinxException):
    """Exception to be raised if a required API key is not found"""


class TargetNameMissingError(ShinxException):
    """A generator requires target_name to be set, but it wasn't"""


class GeneratorBackoffTrigger(ShinxException):
    """Thrown when backoff should be triggered"""


class PluginConfigurationError(ShinxException):
    """Plugin config/description is not usable"""


class BadGeneratorException(PluginConfigurationError):
    """Generator invocation requested is not usable"""


class RateLimitHit(Exception):
    """Raised when a rate limiting response is returned"""


class ConfigFailure(ShinxException):
    """Raised when plugin configuration fails"""


class PayloadFailure(ShinxException):
    """Problem instantiating/using payloads"""


class ReportIncompatibleError(ShinxException):
    """Report references plugins unknown to the current shinx install; the report is not compatible with this version"""
