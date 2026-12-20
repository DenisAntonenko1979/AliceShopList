const CARD_STYLES = `
  :host {
    display: block;
    font-family: var(--paper-font-body1_-_font-family, system-ui, -apple-system, sans-serif);
    color: var(--primary-text-color, #212121);
    box-sizing: border-box;
  }
  * { box-sizing: border-box; }
  .wrap {
    max-width: 820px;
    margin: 0 auto;
    padding: 12px 12px 64px;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 14px;
  }
  .header-left {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .title {
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.02em;
  }
  .count-badge {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    font-size: 13px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 999px;
  }
  .header-actions {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .btn-ghost {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    padding: 7px 11px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
  }
  .btn-ghost:active { transform: scale(0.97); }
  .quick-card {
    background: var(--card-background-color, #fff);
    border-radius: 16px;
    padding: 12px;
    box-shadow: var(--ha-card-box-shadow, 0 2px 8px rgba(0,0,0,0.06));
    border: 1px solid var(--divider-color, rgba(128,128,128,0.18));
    margin-bottom: 14px;
  }
  .quick-row {
    display: flex;
    gap: 8px;
  }
  #quick-input {
    flex: 1;
    min-width: 0;
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 15px;
    outline: none;
  }
  #quick-input:focus {
    border-color: var(--primary-color, #03a9f4);
  }
  .btn-primary {
    border: none;
    background: var(--primary-color, #03a9f4);
    color: #fff;
    padding: 11px 16px;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .btn-primary:disabled { opacity: 0.6; }
  .voice-hint {
    margin-top: 7px;
    font-size: 12px;
    color: var(--secondary-text-color, #757575);
  }
  .error-banner {
    background: rgba(244, 67, 54, 0.12);
    color: #e53935;
    border: 1px solid rgba(244, 67, 54, 0.3);
    padding: 10px 14px;
    border-radius: 12px;
    margin-bottom: 12px;
    font-size: 13px;
  }
  .frequent-bar {
    margin-bottom: 14px;
  }
  .section-label {
    font-size: 12px;
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
    margin-bottom: 7px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 11px;
    border-radius: 999px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
    cursor: pointer;
  }
  .chip:active { transform: scale(0.96); }
  .chip-qty {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
  }
  .cat-group {
    background: var(--card-background-color, #fff);
    border-radius: 16px;
    margin-bottom: 12px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.18));
    overflow: hidden;
    box-shadow: var(--ha-card-box-shadow, 0 2px 6px rgba(0,0,0,0.04));
  }
  .cat-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    background: rgba(128, 128, 128, 0.07);
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
  }
  .cat-title {
    font-size: 14px;
    font-weight: 700;
  }
  .cat-badge {
    font-size: 12px;
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
  }
  .item-list {
    display: flex;
    flex-direction: column;
  }
  .item-row {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 12px;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.12));
  }
  .item-row:last-child { border-bottom: none; }
  .item-row.is-checked { opacity: 0.58; }
  .item-row.is-checked .item-name { text-decoration: line-through; }
  .check-btn {
    background: none;
    border: none;
    padding: 4px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .check-circle {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    border: 2px solid var(--primary-color, #03a9f4);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
    font-weight: 700;
    color: #fff;
  }
  .check-circle.checked {
    background: #43a047;
    border-color: #43a047;
  }
  .item-main {
    flex: 1;
    min-width: 0;
    cursor: pointer;
    padding: 2px 0;
  }
  .item-name {
    font-size: 16px;
    font-weight: 600;
    line-height: 1.25;
    word-break: break-word;
  }
  .item-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    margin-top: 3px;
  }
  .note-pill {
    font-size: 12px;
    padding: 1px 7px;
    border-radius: 6px;
    background: rgba(3, 169, 244, 0.12);
    color: var(--primary-color, #0288d1);
  }
  .who-tag {
    font-size: 11px;
    color: var(--secondary-text-color, #888);
  }
  .stepper {
    display: flex;
    align-items: center;
    gap: 4px;
    flex-shrink: 0;
  }
  .step-btn {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 18px;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
  .step-btn:active { transform: scale(0.92); }
  .qty-pill {
    min-width: 58px;
    padding: 6px 8px;
    border-radius: 9px;
    border: 1px solid transparent;
    background: rgba(128, 128, 128, 0.1);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    text-align: center;
  }
  .qty-readonly {
    font-size: 13px;
    color: var(--secondary-text-color, #888);
    flex-shrink: 0;
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .bought-price-tag {
    font-size: 12px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(67, 160, 71, 0.14);
    color: #2e7d32;
  }
  .empty-state {
    text-align: center;
    padding: 42px 18px;
    background: var(--card-background-color, #fff);
    border-radius: 16px;
    border: 1px dashed var(--divider-color, rgba(128,128,128,0.35));
    margin-bottom: 14px;
  }
  .empty-icon { font-size: 40px; margin-bottom: 8px; }
  .empty-title { font-size: 17px; font-weight: 700; margin-bottom: 6px; }
  .empty-sub { font-size: 13px; color: var(--secondary-text-color, #757575); }
  .checked-section {
    margin-top: 18px;
  }
  .checked-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }
  .checked-toggle {
    background: none;
    border: none;
    color: var(--secondary-text-color, #757575);
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    padding: 4px 2px;
  }
  .btn-danger-ghost {
    background: none;
    border: 1px solid rgba(229, 57, 53, 0.35);
    color: #e53935;
    padding: 5px 10px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .checked-list {
    background: var(--card-background-color, #fff);
    border-radius: 14px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.16));
    overflow: hidden;
  }
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.55);
    display: flex;
    align-items: flex-end;
    justify-content: center;
    z-index: 999;
    padding: 12px;
  }
  @media (min-width: 600px) {
    .modal-backdrop { align-items: center; }
  }
  .modal {
    width: 100%;
    max-width: 460px;
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    border-radius: 18px;
    box-shadow: 0 12px 36px rgba(0,0,0,0.35);
    overflow: hidden;
  }
  .modal-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 16px;
    font-size: 16px;
    font-weight: 700;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.2));
  }
  .icon-btn {
    background: none;
    border: none;
    font-size: 18px;
    color: var(--secondary-text-color, #757575);
    cursor: pointer;
    padding: 4px 8px;
  }
  .modal-body {
    padding: 14px 16px 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 12px;
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
  }
  .field input, .field select {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 15px;
  }
  .row-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  .unit-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: -4px;
  }
  .unit-chip {
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .unit-chip.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .modal-hint {
    font-size: 12px;
    color: var(--secondary-text-color, #757575);
  }
  .modal-actions {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    margin-top: 4px;
  }
  .btn-danger {
    border: none;
    background: rgba(229, 57, 53, 0.14);
    color: #e53935;
    padding: 11px 14px;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }
  .toast {
    position: fixed;
    bottom: 20px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(30, 30, 30, 0.92);
    color: #fff;
    padding: 10px 18px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    z-index: 1000;
    box-shadow: 0 4px 16px rgba(0,0,0,0.3);
  }
  .tabs {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 5px;
    background: rgba(128, 128, 128, 0.12);
    padding: 4px;
    border-radius: 13px;
    margin-bottom: 14px;
  }
  .tab-btn {
    border: none;
    background: transparent;
    color: var(--secondary-text-color, #757575);
    padding: 9px 4px;
    border-radius: 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .tab-btn.active {
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    box-shadow: 0 1px 4px rgba(0,0,0,0.12);
  }
  .period-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }
  .period-pills {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .period-pill {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .period-pill.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 12px;
  }
  .kpi-card {
    background: var(--card-background-color, #fff);
    border: 1px solid var(--divider-color, rgba(128,128,128,0.18));
    border-radius: 14px;
    padding: 12px 10px;
    text-align: center;
  }
  .kpi-card.accent {
    border-color: rgba(3, 169, 244, 0.35);
    background: rgba(3, 169, 244, 0.06);
  }
  .kpi-val {
    font-size: 18px;
    font-weight: 800;
    line-height: 1.2;
  }
  .kpi-lbl {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
    margin-top: 4px;
  }
  .stats-body {
    padding: 10px 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .bar-row {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .bar-top {
    display: flex;
    justify-content: space-between;
    font-size: 13px;
    gap: 8px;
  }
  .bar-nums {
    color: var(--secondary-text-color, #757575);
    white-space: nowrap;
  }
  .bar-track {
    height: 7px;
    background: rgba(128, 128, 128, 0.14);
    border-radius: 999px;
    overflow: hidden;
  }
  .bar-fill {
    height: 100%;
    background: var(--primary-color, #03a9f4);
    border-radius: 999px;
  }
  .rank-num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: rgba(128,128,128,0.14);
    font-size: 12px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .spent-pill {
    font-size: 13px;
    font-weight: 700;
    color: var(--primary-color, #0288d1);
    white-space: nowrap;
  }
  .hist-qty {
    font-size: 13px;
    font-weight: 500;
    color: var(--secondary-text-color, #757575);
    margin-left: 4px;
  }
  .price-btn {
    border: 1px dashed var(--divider-color, rgba(128,128,128,0.4));
    background: transparent;
    color: var(--secondary-text-color, #757575);
    padding: 6px 10px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .price-btn.has-price {
    border-style: solid;
    border-color: rgba(67, 160, 71, 0.4);
    background: rgba(67, 160, 71, 0.1);
    color: #2e7d32;
  }
  .del-mini {
    border: none;
    background: none;
    color: var(--secondary-text-color, #999);
    font-size: 18px;
    padding: 4px 6px;
    cursor: pointer;
  }
  .list-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .list-bar-left {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }
  .list-current-name {
    font-size: 15px;
    font-weight: 700;
  }
  .list-pill {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .list-pill.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .icon-mini {
    border: none;
    background: none;
    font-size: 14px;
    cursor: pointer;
    padding: 3px 5px;
  }
  .btn-new-list {
    border: 1px solid var(--primary-color, #03a9f4);
    background: rgba(3, 169, 244, 0.08);
    color: var(--primary-color, #0288d1);
    padding: 6px 12px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .done-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    background: rgba(67, 160, 71, 0.12);
    border: 1px solid rgba(67, 160, 71, 0.35);
    border-radius: 14px;
    padding: 12px 14px;
    margin-bottom: 12px;
    font-size: 14px;
  }
  .done-sub {
    font-size: 12px;
    color: var(--secondary-text-color, #666);
    margin-top: 3px;
  }
  .check-opt {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    font-size: 13px;
    cursor: pointer;
  }
  .check-opt input { margin-top: 2px; }
  .trip-wrap {
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.12));
  }
  .trip-wrap:last-child { border-bottom: none; }
  .trip-row {
    width: 100%;
    border: none;
    background: transparent;
    color: inherit;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 14px;
    cursor: pointer;
    text-align: left;
  }
  .trip-left {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .trip-arrow {
    font-size: 13px;
    color: var(--secondary-text-color, #757575);
  }
  .trip-items {
    background: rgba(128, 128, 128, 0.05);
    padding: 6px 14px 10px 32px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .trip-item-line {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 13px;
  }
  .trip-item-price {
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
    white-space: nowrap;
  }
  .compact-select {
    padding: 10px 8px;
    border-radius: 12px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
  }
  .menu-body {
    padding: 12px 14px 14px;
  }
  .menu-desc {
    font-size: 13px;
    color: var(--secondary-text-color, #666);
    line-height: 1.4;
    margin-bottom: 8px;
  }
  .macro-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 8px;
  }
  .macro-pill {
    font-size: 12px;
    font-weight: 600;
    padding: 4px 9px;
    border-radius: 8px;
    background: rgba(3, 169, 244, 0.1);
    color: var(--primary-color, #0288d1);
  }
  .ing-list {
    display: flex;
    flex-direction: column;
    gap: 7px;
    margin-bottom: 12px;
  }
  .ing-row {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    font-size: 14px;
    cursor: pointer;
  }
  .ing-row input { margin-top: 3px; }
  .menu-actions {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .steps-box, .dish-card {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.2));
    border-radius: 11px;
    padding: 8px 11px;
    margin-bottom: 8px;
  }
  .steps-box summary, .dish-card summary {
    cursor: pointer;
    font-size: 13px;
    font-weight: 600;
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }
  .steps-list {
    margin: 8px 0 2px;
    padding-left: 18px;
    font-size: 13px;
    line-height: 1.45;
  }
  .steps-list li { margin-bottom: 5px; }
  .dish-inner { padding-top: 8px; }
  .rcpt-row {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 0;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
  }
  .rcpt-main { flex: 1; min-width: 0; }
  .rcpt-name { font-size: 14px; font-weight: 600; }
  .rcpt-match { font-size: 11px; color: #2e7d32; font-weight: 600; }
  .rcpt-price {
    width: 78px;
    padding: 6px 8px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.35));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
    font-weight: 700;
    text-align: right;
  }
  .suggest-box {
    display: none;
    flex-direction: column;
    margin-top: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.25));
    border-radius: 12px;
    overflow: hidden;
    background: var(--primary-background-color, #fafafa);
  }
  .suggest-item {
    border: none;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    background: transparent;
    color: var(--primary-text-color, #212121);
    padding: 9px 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 14px;
    cursor: pointer;
    text-align: left;
  }
  .suggest-item:last-child { border-bottom: none; }
  .deal-card {
    padding: 12px 14px;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    display: flex;
    flex-direction: column;
    gap: 7px;
  }
  .deal-card:last-child { border-bottom: none; }
  .deal-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 10px;
  }
  .deal-price-col {
    text-align: right;
    flex-shrink: 0;
  }
  .deal-price-big {
    font-size: 16px;
    font-weight: 800;
    color: var(--primary-color, #0288d1);
    white-space: nowrap;
  }
  .deal-sub-nums {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
    white-space: nowrap;
  }
  .trend-pill {
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
  }
  .trend-pill.good {
    background: rgba(67, 160, 71, 0.14);
    color: #2e7d32;
  }
  .trend-pill.bad {
    background: rgba(229, 57, 53, 0.13);
    color: #c62828;
  }
  .shrink-badge {
    font-size: 11px;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: 8px;
    background: rgba(255, 152, 0, 0.15);
    color: #e65100;
    display: inline-block;
  }
  .store-badge {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(128, 128, 128, 0.12);
    color: var(--primary-text-color, #333);
  }
  .deal-actions-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 2px;
  }
  .store-links {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .store-link-btn {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 8px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 11px;
    font-weight: 600;
    text-decoration: none;
  }
  .store-link-btn:hover {
    border-color: var(--primary-color, #03a9f4);
  }
  .btn-online-compare {
    border: 1px solid var(--primary-color, #03a9f4);
    background: rgba(3, 169, 244, 0.09);
    color: var(--primary-color, #0288d1);
    padding: 5px 10px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .spark-svg {
    display: block;
    margin-left: auto;
    margin-top: 2px;
  }
  .offer-row {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.2));
    border-radius: 12px;
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 5px;
    background: var(--primary-background-color, #fafafa);
  }
  .offer-row.is-best {
    border-color: rgba(67, 160, 71, 0.55);
    background: rgba(67, 160, 71, 0.06);
  }
  .offer-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
  }
  .old-price {
    text-decoration: line-through;
    color: var(--secondary-text-color, #888);
    font-size: 12px;
    margin-right: 5px;
  }
  .promo-badge {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(229, 57, 53, 0.14);
    color: #d32f2f;
  }
  .promo-card {
    padding: 10px 12px;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .promo-card:last-child { border-bottom: none; }
  .store-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-top: 4px;
  }
  .store-chip {
    padding: 4px 9px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .store-chip.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .pipeline-cta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 14px;
    border-radius: 14px;
    border: 1px solid rgba(3, 169, 244, 0.35);
    background: rgba(3, 169, 244, 0.08);
    margin-bottom: 12px;
    cursor: pointer;
    width: 100%;
    color: var(--primary-text-color, #212121);
    text-align: left;
  }
  .pipeline-cta-title {
    font-size: 13px;
    font-weight: 700;
  }
  .pipeline-cta-sub {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
  }
  .basket-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 8px;
    padding: 12px;
  }
  .basket-card {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.22));
    border-radius: 12px;
    padding: 10px;
    background: var(--primary-background-color, #fafafa);
    text-align: center;
  }
  .basket-card.winner {
    border-color: rgba(67, 160, 71, 0.55);
    background: rgba(67, 160, 71, 0.09);
  }
  .mode-pills {
    display: flex;
    gap: 5px;
    flex-wrap: wrap;
  }
  .mode-btn {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    padding: 5px 9px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .mode-btn.suggested {
    border-color: var(--primary-color, #03a9f4);
    background: rgba(3, 169, 244, 0.1);
    color: var(--primary-color, #0288d1);
  }
  .mode-btn.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .sku-badge {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(255, 193, 7, 0.18);
    color: #b26a00;
  }
  .online-best-box {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    padding: 7px 10px;
    border-radius: 10px;
    background: rgba(67, 160, 71, 0.1);
    border: 1px solid rgba(67, 160, 71, 0.3);
    font-size: 12px;
  }
  .btn-sku-pick {
    border: 1px solid rgba(255, 160, 0, 0.55);
    background: rgba(255, 193, 7, 0.14);
    color: #b26a00;
    padding: 4px 9px;
    border-radius: 8px;
    font-size: 11px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
`;
