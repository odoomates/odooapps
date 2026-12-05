from odoo import _, fields, models


class FecValidatorWizard(models.TransientModel):
    _name = "fec.validator.wizard"
    _description = "FEC validation wizard"

    file_data = fields.Binary(
        string="FEC file",
        required=True,
    )

    file_name = fields.Char(
        string="Filename",
    )

    result = fields.Text(
        string="Validation result",
        readonly=True,
    )

    def action_validate(self):
        self.ensure_one()

        result = self.env[
            "fec.validator"
        ].validate(self.file_data)

        if result["ok"]:
            status = _("CONFORMING")
        else:
            status = _("ERRORS")

        parts = [
            status,
            _("Encoding: %s") % result["encoding"],
            _("Rows: %s") % result["rows"],
        ]

        if result["errors"]:
            parts.append(
                _("Errors:\n%s")
                % "\n".join(result["errors"])
            )

        if result["warnings"]:
            parts.append(
                _("Warnings:\n%s")
                % "\n".join(result["warnings"])
            )

        self.result = "\n\n".join(parts)

        return {
            "type": "ir.actions.act_window",
            "name": _("Validate FEC"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }