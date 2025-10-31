from odoo.tools.float_utils import float_round
from odoo import api, models, _
from odoo.exceptions import ValidationError
from odoo.tools.misc import formatLang

import logging

_logger = logging.getLogger(__name__)


class AccountTax(models.Model):
    _inherit = "account.tax"

    @api.model
    def _prepare_tax_totals(
        self, base_lines, currency, tax_lines=None, is_company_currency_requested=False
    ):
        """
        This function adds the alternate currency tax amounts to tax_totals.
        In it, the parent function is executed 2 times, once for the original
        currency and once for the alternate currency.

        The data that is brought is not recalculated, that is, it comes from the lines of the entry
        ------
        Parameters: (Parameters inherited)
            base_lines: list of dict
            currency: res.currency
        ------
        Returns: (Return inherited)
            dict: Now returns additionally:
            "subtotal": float
            "formatted_subtotal": str
            "discount_amount": float
            "foreign_subtotal": float
            "foreign_formatted_subtotal": str
            "formatted_discount_amount": str
            "groups_by_foreign_subtotal": dict
            "foreign_discount_amount": float
            "foreign_formatted_discount_amount": str
            "foreign_subtotals": list of dict
            "foreign_amount_untaxed": float
            "foreign_amount_total": float
            "foreign_formatted_amount_untaxed": str
            "foreign_formatted_amount_total": str
        """
        try:
            foreign_currency = self.env.company.foreign_currency_id or False
        except Exception as e:
            _logger.error(f"[TAX TOTALS] Error accessing foreign_currency_id: {e}")
            raise

        _logger.info(f"[TAX TOTALS] Computing tax totals for company: {self.env.company.name}")
        _logger.info(f"[TAX TOTALS] foreign_currency_id field exists: {hasattr(self.env.company, 'foreign_currency_id')}")
        _logger.info(f"[TAX TOTALS] foreign_currency_id value: {foreign_currency}")
        _logger.info(f"[TAX TOTALS] foreign_currency_id is False/None: {not foreign_currency}")

        if not foreign_currency:
            _logger.error(f"[TAX TOTALS] No foreign currency configured! Raising ValidationError")
            _logger.error(f"[TAX TOTALS] Company fields: {self.env.company._fields.keys()}")
            raise ValidationError(_("No foreign currency configured in the company"))

        # Base Currency
        res = super()._prepare_tax_totals(
            base_lines,
            currency,
            tax_lines,
            is_company_currency_requested=is_company_currency_requested,
        )
        res_without_discount = res.copy()
        has_discount = not currency.is_zero(sum([line["discount"] for line in base_lines]))

        if has_discount:
            base_without_discount = [line.copy() for line in base_lines if line]
            for base_line in base_without_discount:
                base_line["discount"] = 0

            res_without_discount = super()._prepare_tax_totals(
                base_without_discount,
                currency,
                tax_lines,
                is_company_currency_requested=is_company_currency_requested,
            )

        foreign_base_lines, foreign_tax_lines = self.get_foreign_base_tax_lines(
            base_lines, tax_lines, foreign_currency
        )

        # Foreign Currency
        foreign_taxes = super()._prepare_tax_totals(
            foreign_base_lines,
            foreign_currency,
            foreign_tax_lines,
            is_company_currency_requested=is_company_currency_requested,
        )

        foreign_taxes_without_discount = foreign_taxes.copy()
        if has_discount:
            foreign_without_discount = [line.copy() for line in foreign_base_lines if line]
            for foreign_base_line in foreign_without_discount:
                foreign_base_line["discount"] = 0

            foreign_taxes_without_discount = super()._prepare_tax_totals(
                foreign_without_discount,
                foreign_currency,
                foreign_tax_lines,
                is_company_currency_requested=is_company_currency_requested,
            )

        res["groups_by_foreign_subtotal"] = foreign_taxes["groups_by_subtotal"]
        res["foreign_subtotals"] = foreign_taxes["subtotals"]
        res["foreign_amount_untaxed"] = foreign_taxes["amount_untaxed"]
        res["foreign_amount_total"] = foreign_taxes["amount_total"]
        res["foreign_formatted_amount_untaxed"] = foreign_taxes["formatted_amount_untaxed"]
        res["foreign_formatted_amount_total"] = foreign_taxes["formatted_amount_total"]

        res["show_discount"] = self.env.company.show_discount_on_moves

        res["subtotal"] = res_without_discount["amount_untaxed"]
        res["formatted_subtotal"] = formatLang(self.env, res["subtotal"], currency_obj=currency)

        res["foreign_subtotal"] = foreign_taxes_without_discount["amount_untaxed"]
        res["foreign_formatted_subtotal"] = formatLang(
            self.env, res["foreign_subtotal"], currency_obj=foreign_currency
        )

        res["discount_amount"] = res["amount_untaxed"] - res_without_discount["amount_untaxed"]
        res["formatted_discount_amount"] = formatLang(
            self.env, res["discount_amount"], currency_obj=currency
        )
        res["foreign_discount_amount"] = (
            foreign_taxes["amount_untaxed"] - foreign_taxes_without_discount["amount_untaxed"]
        )
        res["foreign_formatted_discount_amount"] = formatLang(
            self.env, res["foreign_discount_amount"], currency_obj=foreign_currency
        )
        return res

    def get_foreign_base_tax_lines(self, base_lines, tax_lines, currency):
        """Convert base lines to foreign currency values for tax computation."""
        foreign_base_lines = [line.copy() for line in base_lines if line]

        for base_line in foreign_base_lines:
            # Check if this is from _prepare_tax_totals (has 'record') or _get_tax_totals_summary (has 'line')
            record = base_line.get("record") or base_line.get("line")
            if not record:
                _logger.warning(f"[GET FOREIGN BASE] No record/line found in base_line, keys: {base_line.keys()}")
                continue

            # Check if the record has foreign currency fields
            has_foreign_price = hasattr(record, 'foreign_price') and record.foreign_price
            has_foreign_subtotal = hasattr(record, 'foreign_subtotal') and record.foreign_subtotal

            if has_foreign_price and has_foreign_subtotal:
                # Use foreign currency values
                base_line["price_unit"] = record.foreign_price
                base_line["price_subtotal"] = record.foreign_subtotal
            else:
                # Convert from base currency to foreign currency using rate
                if hasattr(record, 'foreign_inverse_rate') and record.foreign_inverse_rate:
                    rate = record.foreign_inverse_rate
                    base_line["price_unit"] = record.price_unit * rate
                    base_line["price_subtotal"] = record.price_subtotal * rate
                else:
                    # No conversion available, use base values
                    base_line["price_unit"] = record.price_unit
                    base_line["price_subtotal"] = record.price_subtotal

        # For _get_tax_totals_summary, we don't need to handle tax_lines
        # The parent method will recompute them from base_lines
        return foreign_base_lines, None

    @api.model
    def _get_tax_totals_summary(self, base_lines, currency, company, cash_rounding=None):
        """
        Override to add foreign currency totals for sale/purchase orders.
        This method is used by sale and purchase orders instead of _prepare_tax_totals.
        """
        _logger.info(f"[TAX TOTALS SUMMARY] _get_tax_totals_summary called")

        # Get base totals from parent
        res = super()._get_tax_totals_summary(base_lines, currency, company, cash_rounding)

        _logger.info(f"[TAX TOTALS SUMMARY] Base res keys: {list(res.keys())}")
        _logger.info(f"[TAX TOTALS SUMMARY] Has subtotals_order: {'subtotals_order' in res}")
        _logger.info(f"[TAX TOTALS SUMMARY] Has groups_by_subtotal: {'groups_by_subtotal' in res}")

        try:
            foreign_currency = company.foreign_currency_id or False
        except Exception as e:
            _logger.error(f"[TAX TOTALS SUMMARY] Error accessing foreign_currency_id: {e}")
            return res

        _logger.info(f"[TAX TOTALS SUMMARY] foreign_currency: {foreign_currency}")

        if not foreign_currency:
            _logger.warning(f"[TAX TOTALS SUMMARY] No foreign currency configured, returning base totals only")
            return res

        # Compute foreign currency totals
        foreign_base_lines, _ = self.get_foreign_base_tax_lines(base_lines, None, foreign_currency)
        foreign_res = super()._get_tax_totals_summary(foreign_base_lines, foreign_currency, company, cash_rounding)

        # Add foreign currency fields to result
        res["foreign_amount_untaxed"] = foreign_res.get("base_amount_currency", 0.0)
        res["foreign_amount_total"] = foreign_res.get("total_amount_currency", 0.0)
        res["foreign_formatted_amount_untaxed"] = formatLang(
            self.env, res["foreign_amount_untaxed"], currency_obj=foreign_currency
        )
        res["foreign_formatted_amount_total"] = formatLang(
            self.env, res["foreign_amount_total"], currency_obj=foreign_currency
        )

        # Add additional foreign currency data for the frontend
        res["foreign_subtotals"] = foreign_res.get("subtotals", [])
        res["groups_by_foreign_subtotal"] = foreign_res.get("groups_by_subtotal", {})
        res["foreign_subtotals_order"] = foreign_res.get("subtotals_order", {})

        _logger.info(f"[TAX TOTALS SUMMARY] Added foreign totals to result")
        return res
