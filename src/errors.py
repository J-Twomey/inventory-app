from collections.abc import Iterable


class InvalidFieldsError(ValueError):
    """A ValueError that names the fields at fault, so a form can highlight them"""

    def __init__(
        self,
        message: str,
        fields: Iterable[str],
    ) -> None:
        super().__init__(message)
        self.fields = tuple(fields)
