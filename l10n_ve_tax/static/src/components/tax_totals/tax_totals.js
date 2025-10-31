/** @odoo-module **/

import { formatFloat, formatMonetary } from "@web/views/fields/formatters";
import { parseFloat } from "@web/views/fields/parsers";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { registry } from "@web/core/registry";

import { TaxTotalsComponent } from "@account/components/tax_totals/tax_totals";

const { Component, onPatched, onWillUpdateProps, useRef, toRaw, useState } = owl;


export class TaxTotalsComponents extends TaxTotalsComponent {
  get currencyId() {
    return this.props.record.data.foreign_currency_id;
  }

  formatData(props) {
    let totals = JSON.parse(JSON.stringify(toRaw(props.record.data[this.props.name])));
    if (!totals) {
      return;
    }
    console.log('[TAX TOTALS JS] formatData called with totals:', totals);
    console.log('[TAX TOTALS JS] totals keys:', Object.keys(totals));
    console.log('[TAX TOTALS JS] Has subtotals_order:', 'subtotals_order' in totals);
    console.log('[TAX TOTALS JS] Has foreign_subtotals_order:', 'foreign_subtotals_order' in totals);
    console.log('[TAX TOTALS JS] Has groups_by_subtotal:', 'groups_by_subtotal' in totals);
    console.log('[TAX TOTALS JS] Has groups_by_foreign_subtotal:', 'groups_by_foreign_subtotal' in totals);
    const currencyFmtOpts = { currencyId: props.record.data.currency_id && props.record.data.currency_id[0] };

    // Use foreign subtotals if available, otherwise use base subtotals
    let subtotals = totals.foreign_subtotals || totals.subtotals || [];

    // For sale/purchase orders (using _get_tax_totals_summary), subtotals are already computed
    // For invoices (using _prepare_tax_totals), we need to compute them from groups_by_subtotal
    if (totals.subtotals_order && totals.groups_by_subtotal) {
      // Invoice structure - compute subtotals from groups
      let amount_untaxed = totals.amount_untaxed;
      let amount_tax = 0;
      subtotals = [];
      const subtotals_order = totals.subtotals_order;
      for (let subtotal_title of Object.keys(subtotals_order).sort((a, b) => subtotals_order[a] - subtotals_order[b])) {
        let amount_total = amount_untaxed + amount_tax;
        subtotals.push({
          'name': subtotal_title,
          'amount': amount_total,
          'formatted_amount': formatMonetary(amount_total, currencyFmtOpts),
        });
        let group = totals.groups_by_subtotal[subtotal_title];
        for (let i in group) {
          amount_tax = amount_tax + group[i].tax_group_amount;
        }
      }
    }
    totals.subtotals = subtotals;

    // Compute totals - for sale/purchase orders, use the already computed values
    let amount_total = totals.total_amount_currency || totals.foreign_amount_total || 0;
    totals.amount_total = amount_total;
    totals.formatted_amount_total = formatMonetary(amount_total, currencyFmtOpts);

    // Format tax groups if they exist (only for invoices)
    const groups_by_subtotal = totals.groups_by_subtotal || totals.groups_by_foreign_subtotal || {};
    for (let group_name of Object.keys(groups_by_subtotal)) {
      let group = groups_by_subtotal[group_name];
      if (group) {
        for (let key in group) {
          group[key].formatted_tax_group_amount = formatMonetary(group[key].tax_group_amount, currencyFmtOpts);
          group[key].formatted_tax_group_base_amount = formatMonetary(group[key].tax_group_base_amount, currencyFmtOpts);
        }
      }
    }
    this.totals = totals;
  }
}
TaxTotalsComponents.template = "l10n_ve_tax.TaxForeignTotalsField";
TaxTotalsComponents.props = {
  ...standardFieldProps,
};

export const taxTotalsComponent = {
  component: TaxTotalsComponents,
};

const fieldsRegistry = registry.category("fields");

if (!fieldsRegistry.contains("account-tax-foreign-totals-field")) {
    fieldsRegistry.add("account-tax-foreign-totals-field", taxTotalsComponent);
}