class OptimizerError(RuntimeError):
    """Base error shown to the user without a traceback."""


class DiscoveryError(OptimizerError):
    """Steam or Garry's Mod could not be located."""


class ArchiveError(OptimizerError):
    """A GMA archive is invalid or unsupported."""


class ConversionError(OptimizerError):
    """VTFCmd failed or produced an invalid texture."""


class DeploymentError(OptimizerError):
    """Managed override deployment failed safely."""

