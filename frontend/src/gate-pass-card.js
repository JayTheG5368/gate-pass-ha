import { LitElement, css, html } from 'lit';
import QRCode from 'qrcode';

const COPY_CLEAR_MS = 120000;
const AUTO_REFRESH_MS = 60000;
const DEFAULT_CREATION_LIMITS = {
  max_duration_hours: 720,
  max_uses: 1000,
  allow_unlimited_uses: true,
  restricted: false,
  max_active_passes: null,
};

const DURATION_OPTIONS = {
  de: [
    [0.25, '15 Minuten'], [0.5, '30 Minuten'], [1, '1 Stunde'], [2, '2 Stunden'],
    [4, '4 Stunden'], [8, '8 Stunden'], [12, '12 Stunden'], [24, '1 Tag'],
    [48, '2 Tage'], [72, '3 Tage'], [168, '1 Woche'],
  ],
  en: [
    [0.25, '15 minutes'], [0.5, '30 minutes'], [1, '1 hour'], [2, '2 hours'],
    [4, '4 hours'], [8, '8 hours'], [12, '12 hours'], [24, '1 day'],
    [48, '2 days'], [72, '3 days'], [168, '1 week'],
  ],
};

const USE_OPTIONS = {
  de: [[1, '1 Nutzung'], [2, '2 Nutzungen'], [3, '3 Nutzungen'], [5, '5 Nutzungen'], [10, '10 Nutzungen'], [0, 'Unbegrenzt']],
  en: [[1, '1 use'], [2, '2 uses'], [3, '3 uses'], [5, '5 uses'], [10, '10 uses'], [0, 'Unlimited']],
};

const TEXT = {
  de: {
    title: 'Gate Pass', active: 'Aktive Zugänge', create: 'Zugang erstellen',
    label: 'Name oder Zweck', labelPlaceholder: 'z. B. Paketdienst',
    duration: 'Gültigkeit (Stunden)', uses: 'Maximale Nutzungen',
    validFrom: 'Gültig ab', startNow: 'Sofort', startTwoHours: 'In 2 Stunden',
    startFourHours: 'In 4 Stunden', startTomorrow: 'Morgen (gleiche Uhrzeit)',
    startCustom: 'Datum und Uhrzeit wählen', customStart: 'Startzeitpunkt',
    unlimited: '0 = unbegrenzt', cancel: 'Abbrechen', submit: 'Link erstellen',
    noPasses: 'Keine aktiven Zugänge', expires: 'Läuft ab in', starts: 'Startet in', used: 'genutzt',
    revoke: 'Zugang widerrufen', revokeAll: 'Alle widerrufen', refresh: 'Aktualisieren',
    created: 'Zugang erstellt', copy: 'Link kopieren', share: 'Teilen', close: 'Schließen',
    copied: 'Link kopiert', copyHint: 'Bitte „Link kopieren“ antippen oder den Link manuell auswählen.', shareFallback: 'Teilen nicht verfügbar - Link kopiert',
    qrAlt: 'QR-Code für den Gastzugang', invalidStart: 'Ungültiger Startzeitpunkt.',
    secretHint: 'Der vollständige Link wird nur jetzt angezeigt.',
    loadError: 'Gate-Pass-Daten konnten nicht geladen werden.',
    createError: 'Zugang konnte nicht erstellt werden.',
    activeLimitHint: 'Aktive oder geplante Links an diesem Zugangspunkt: {count} / {limit}',
    creatorActiveLimitHint: 'Deine aktiven oder geplanten Links: {count} / {limit}',
    accessPointLimitError: 'Die Grenze von {limit} aktiven oder geplanten Links an diesem Zugangspunkt ist erreicht. Widerrufe einen eigenen Link oder wende dich an einen Administrator.',
    creatorLimitError: 'Du hast die Grenze von {limit} eigenen aktiven oder geplanten Links erreicht. Widerrufe einen Link oder warte, bis er abläuft.',
    revokeError: 'Zugang konnte nicht widerrufen werden.',
    confirmOne: 'Zugang "{label}" wirklich widerrufen?',
    confirmAll: 'Wirklich alle aktiven Zugänge widerrufen?', days: 'T', hours: 'Std', minutes: 'Min',
    cardTitle: 'Kartentitel', cardTitlePlaceholder: 'z. B. Tor-Zugänge',
    cardIcon: 'Kartensymbol', cardIconPlaceholder: 'mdi:garage-variant',
    defaultName: 'Standardname', defaultNamePlaceholder: 'Link von {user}',
    activity: 'Verlauf', noActivity: 'Noch keine Aktivitäten', clearActivity: 'Verlauf löschen',
    confirmClearActivity: 'Den gesamten Aktivitätsverlauf dauerhaft löschen?',
    clearActivityError: 'Verlauf konnte nicht gelöscht werden.',
    activityCreated: 'Zugang erstellt', activityUsed: 'Zugang verwendet',
    activityRevoked: 'Zugang widerrufen', activityUnknown: 'Aktivität',
    activitySent: 'Befehl gesendet, Bewegung nicht überprüft',
    activityPartial: 'Bewegung bestätigt, Abschluss unbestätigt',
    activityUnconfirmed: 'Torreaktion unbestätigt',
    activityMotionConfirmed: 'Torbewegung bestätigt',
    activityOpened: 'Tor vollständig geöffnet', activityClosed: 'Tor vollständig geschlossen',
    activityTargetUnconfirmed: 'Zielendlage nicht bestätigt',
    activityMovementUnconfirmed: 'Keine Torbewegung bestätigt',
    activityFeedbackUnavailable: 'Rückmeldung nicht verfügbar, Abschluss unbestätigt',
    activityFeedbackInconsistent: 'Rückmeldung widersprüchlich, Abschluss unbestätigt',
    activityActionFailed: 'Aktion meldete Fehler, Abschluss unbestätigt',
    activityServiceTimeout: 'Aktion ohne rechtzeitige Antwort, Abschluss unbestätigt',
    activityVerificationCancelled: 'Prüfung abgebrochen, Abschluss unbestätigt',
    accessPoint: 'Zugangspunkt', chooseInCard: 'In der Karte auswählen',
    presets: 'Schnellvorlagen', exportActivity: 'CSV exportieren',
    exportError: 'CSV-Export konnte nicht erstellt werden.',
    defaultDuration: 'Standard-Gültigkeit', defaultUses: 'Standard-Nutzungen',
    addPreset: 'Vorlage hinzufügen', presetName: 'Name der Vorlage',
    presetLabel: 'Name des Zugangs', presetStart: 'Start', removePreset: 'Vorlage entfernen',
  },
  en: {
    title: 'Gate Pass', active: 'Active passes', create: 'Create pass',
    label: 'Name or purpose', labelPlaceholder: 'e.g. parcel delivery',
    duration: 'Validity (hours)', uses: 'Maximum uses', unlimited: '0 = unlimited',
    validFrom: 'Valid from', startNow: 'Immediately', startTwoHours: 'In 2 hours',
    startFourHours: 'In 4 hours', startTomorrow: 'Tomorrow (same time)',
    startCustom: 'Choose date and time', customStart: 'Start date and time',
    cancel: 'Cancel', submit: 'Create link', noPasses: 'No active passes',
    expires: 'Expires in', starts: 'Starts in', used: 'used', revoke: 'Revoke pass', revokeAll: 'Revoke all',
    refresh: 'Refresh', created: 'Pass created', copy: 'Copy link', share: 'Share',
    close: 'Close', copied: 'Link copied', copyHint: 'Tap “Copy link” or select the link manually.', shareFallback: 'Sharing unavailable - link copied',
    qrAlt: 'QR code for guest access', invalidStart: 'Invalid start date and time.',
    secretHint: 'The complete link is only displayed now.',
    loadError: 'Gate Pass data could not be loaded.', createError: 'Pass could not be created.',
    activeLimitHint: 'Active or scheduled links at this access point: {count} / {limit}',
    creatorActiveLimitHint: 'Your active or scheduled links: {count} / {limit}',
    accessPointLimitError: 'The limit of {limit} active or scheduled links at this access point has been reached. Revoke one of your links or contact an administrator.',
    creatorLimitError: 'You have reached the limit of {limit} own active or scheduled links. Revoke a link or wait for it to expire.',
    revokeError: 'Pass could not be revoked.', confirmAll: 'Revoke all active passes?',
    confirmOne: 'Really revoke "{label}"?',
    days: 'd', hours: 'h', minutes: 'm',
    cardTitle: 'Card title', cardTitlePlaceholder: 'e.g. Gate access',
    cardIcon: 'Card icon', cardIconPlaceholder: 'mdi:garage-variant',
    defaultName: 'Default name', defaultNamePlaceholder: 'Link by {user}',
    activity: 'Activity', noActivity: 'No activity yet', clearActivity: 'Clear activity',
    confirmClearActivity: 'Permanently clear the complete activity history?',
    clearActivityError: 'Activity could not be cleared.',
    activityCreated: 'Pass created', activityUsed: 'Pass used',
    activityRevoked: 'Pass revoked', activityUnknown: 'Activity',
    activitySent: 'Command sent, movement not checked',
    activityPartial: 'Movement confirmed, completion unconfirmed',
    activityUnconfirmed: 'Gate response unconfirmed',
    activityMotionConfirmed: 'Gate movement confirmed',
    activityOpened: 'Gate fully open', activityClosed: 'Gate fully closed',
    activityTargetUnconfirmed: 'Target position not confirmed',
    activityMovementUnconfirmed: 'No gate movement confirmed',
    activityFeedbackUnavailable: 'Feedback unavailable, completion unconfirmed',
    activityFeedbackInconsistent: 'Feedback inconsistent, completion unconfirmed',
    activityActionFailed: 'Action reported an error, completion unconfirmed',
    activityServiceTimeout: 'Action timed out, completion unconfirmed',
    activityVerificationCancelled: 'Verification cancelled, completion unconfirmed',
    accessPoint: 'Access point', chooseInCard: 'Choose in card',
    presets: 'Quick presets', exportActivity: 'Export CSV',
    exportError: 'CSV export could not be created.',
    defaultDuration: 'Default validity', defaultUses: 'Default uses',
    addPreset: 'Add preset', presetName: 'Preset name',
    presetLabel: 'Pass label', presetStart: 'Start', removePreset: 'Remove preset',
  },
};

class GatePassCard extends LitElement {
  static properties = {
    _hass: { state: true },
    _config: { state: true },
    _passes: { state: true },
    _activity: { state: true },
    _view: { state: true },
    _accessName: { state: true },
    _showForm: { state: true },
    _newPass: { state: true },
    _qrDataUrl: { state: true },
    _loading: { state: true },
    _error: { state: true },
    _notice: { state: true },
    _startOption: { state: true },
    _customStart: { state: true },
    _accessPoints: { state: true },
    _selectedAccessPoint: { state: true },
    _draftDuration: { state: true },
    _draftUses: { state: true },
    _permissions: { state: true },
    _creationLimits: { state: true },
  };

  constructor() {
    super();
    this._passes = [];
    this._activity = [];
    this._view = 'active';
    this._accessName = '';
    this._showForm = false;
    this._newPass = null;
    this._qrDataUrl = '';
    this._loading = false;
    this._error = '';
    this._notice = '';
    this._startOption = 'now';
    this._customStart = '';
    this._accessPoints = [];
    this._selectedAccessPoint = '';
    this._draftDuration = null;
    this._draftUses = null;
    this._permissions = { can_create: false, can_manage: false, can_revoke: false };
    this._creationLimits = { ...DEFAULT_CREATION_LIMITS };
    this._draftLabel = null;
    this._eventUnsubs = [];
    this._clearTimer = null;
    this._refreshTimer = null;
    this._refreshPending = false;
    this._refreshGeneration = 0;
  }

  setConfig(config) {
    const previousAccessPoint = this._config?.access_point || '';
    this._config = {
      title: '', icon: 'mdi:garage-variant', default_name: '',
      default_duration: 1, default_max_uses: 1, presets: [], ...config,
    };
    if (!Array.isArray(this._config.presets)) this._config.presets = [];
    if (this._hass && previousAccessPoint !== (this._config.access_point || '')) {
      this._selectedAccessPoint = this._config.access_point || '';
      this._initialize();
    }
  }

  set hass(hass) {
    const firstLoad = !this._hass;
    this._hass = hass;
    if (firstLoad) {
      this._initialize();
      this._subscribe();
    }
  }

  connectedCallback() {
    super.connectedCallback();
    if (this._hass && this._eventUnsubs.length === 0) this._subscribe();
    this._startAutoRefresh();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._unsubscribe();
    if (this._clearTimer) clearTimeout(this._clearTimer);
    if (this._refreshTimer) clearInterval(this._refreshTimer);
    this._refreshTimer = null;
  }

  get _text() {
    return TEXT[this._hass?.language === 'de' ? 'de' : 'en'];
  }

  async _initialize() {
    try { await this._loadAccessPoints(); } catch (_) { /* refresh reports service errors */ }
    await this._refresh();
  }

  async _loadAccessPoints() {
    if (!this._hass) return;
    const result = await this._hass.callWS({
      type: 'call_service', domain: 'gate_pass', service: 'list_access_points', return_response: true,
    });
    this._accessPoints = result?.response?.access_points || [];
    const available = new Set(this._accessPoints.map((item) => item.config_entry_id));
    const fixed = String(this._config?.access_point || '');
    if (fixed) this._selectedAccessPoint = fixed;
    else if (!available.has(this._selectedAccessPoint)) {
      this._selectedAccessPoint = this._accessPoints[0]?.config_entry_id || '';
    }
    const selected = this._accessPoints.find(
      (item) => item.config_entry_id === this._selectedAccessPoint,
    );
    this._permissions = selected?.permissions
      || { can_create: false, can_manage: false, can_revoke: false };
    this._creationLimits = selected?.creation_limits
      || { ...DEFAULT_CREATION_LIMITS };
  }

  _serviceData(extra = {}) {
    return this._selectedAccessPoint
      ? { config_entry_id: this._selectedAccessPoint, ...extra }
      : { ...extra };
  }

  _serviceDataFor(entryId, extra = {}) {
    return entryId ? { config_entry_id: entryId, ...extra } : { ...extra };
  }

  _startAutoRefresh() {
    if (this._refreshTimer) return;
    this._refreshTimer = setInterval(() => {
      this.requestUpdate();
      this._refresh();
    }, AUTO_REFRESH_MS);
  }

  async _subscribe() {
    if (!this._hass?.connection || this._eventUnsubs.length) return;
    try {
      for (const event of ['gate_pass_created', 'gate_pass_revoked', 'gate_pass_used', 'gate_pass_attempted', 'gate_pass_activity_cleared']) {
        const unsubscribe = await this._hass.connection.subscribeEvents((message) => {
          const entryId = message?.data?.config_entry_id;
          if (!entryId || entryId === this._selectedAccessPoint) this._refresh();
        }, event);
        this._eventUnsubs.push(unsubscribe);
      }
    } catch (_) {
      this._unsubscribe();
    }
  }

  _unsubscribe() {
    for (const unsubscribe of this._eventUnsubs) {
      try { unsubscribe(); } catch (_) { /* no-op */ }
    }
    this._eventUnsubs = [];
  }

  async _refresh() {
    if (!this._hass) return;
    if (this._loading) {
      this._refreshPending = true;
      return;
    }
    if (!this._selectedAccessPoint) {
      try { await this._loadAccessPoints(); } catch (_) { /* handled below */ }
    }
    const entryId = this._selectedAccessPoint;
    if (!entryId) return;
    const generation = ++this._refreshGeneration;
    this._loading = true;
    try {
      const [passesResult, activityResult] = await Promise.all([
        this._hass.callWS({
          type: 'call_service', domain: 'gate_pass', service: 'list_passes', return_response: true,
          service_data: this._serviceDataFor(entryId),
        }),
        this._hass.callWS({
          type: 'call_service', domain: 'gate_pass', service: 'list_activity', return_response: true,
          service_data: this._serviceDataFor(entryId),
        }),
      ]);
      if (generation !== this._refreshGeneration || entryId !== this._selectedAccessPoint) return;
      this._passes = passesResult?.response?.passes || [];
      this._creationLimits = passesResult?.response?.creation_limits || this._creationLimits;
      this._activity = activityResult?.response?.activity || [];
      this._permissions = passesResult?.response?.permissions
        || activityResult?.response?.permissions
        || this._permissions;
      this._accessName = passesResult?.response?.access_name || activityResult?.response?.access_name || '';
      this._error = '';
    } catch (error) {
      if (entryId === this._selectedAccessPoint) {
        this._error = `${this._text.loadError} ${error.message || ''}`.trim();
      }
    } finally {
      this._loading = false;
      if (this._refreshPending) {
        this._refreshPending = false;
        await this._refresh();
      }
    }
  }

  async _refreshAll() {
    if (this._loading) {
      this._refreshPending = true;
      return;
    }
    try {
      await this._loadAccessPoints();
      await this._refresh();
    } catch (error) {
      this._error = `${this._text.loadError} ${error.message || ''}`.trim();
    }
  }

  async _accessPointChanged(event) {
    this._selectedAccessPoint = event.currentTarget.value;
    const selected = this._accessPoints.find(
      (item) => item.config_entry_id === this._selectedAccessPoint,
    );
    this._permissions = selected?.permissions
      || { can_create: false, can_manage: false, can_revoke: false };
    this._creationLimits = selected?.creation_limits
      || { ...DEFAULT_CREATION_LIMITS };
    this._passes = [];
    this._activity = [];
    this._accessName = '';
    this._showForm = false;
    this._closeResult();
    await this._refresh();
  }

  async _createPass(event) {
    event.preventDefault();
    if (this._loading) return;
    const form = new FormData(event.currentTarget);
    const accessPoint = this._selectedAccessPoint;
    const owner = this._hass.user?.id;
    this._loading = true;
    this._error = '';
    try {
      const serviceData = {
        label: form.get('label') || 'Gast',
        duration_hours: Number(form.get('duration_hours')),
        max_uses: Number(form.get('max_uses')),
      };
      const validFrom = this._validFromForm(form);
      if (validFrom) serviceData.valid_from = validFrom;
      const result = await this._hass.callWS({
        type: 'call_service', domain: 'gate_pass', service: 'create_pass', return_response: true,
        service_data: this._serviceData(serviceData),
      });
      if (accessPoint !== this._selectedAccessPoint || owner !== this._hass.user?.id) return;
      this._newPass = result?.response || null;
      this._qrDataUrl = '';
      const url = this._newPass?.guest_url;
      if (url) {
        // Start the clipboard request before generating the QR code. A permission
        // prompt must never hold up the result, refresh or expiry timer.
        void this._copy(url, this._text.copied, true);
        QRCode.toDataURL(url, {
          width: 260, margin: 1, errorCorrectionLevel: 'M',
          color: { dark: '#111816', light: '#ffffff' },
        }).then(image => {
          if (this._newPass?.guest_url === url) this._qrDataUrl = image;
        }).catch(() => { /* The URL remains usable without the QR code. */ });
      }
      this._showForm = false;
      this._startOption = 'now';
      this._customStart = '';
      this._draftLabel = null;
      this._draftDuration = null;
      this._draftUses = null;
      this._scheduleClear();
    } catch (error) {
      this._error = `${this._text.createError} ${this._creationError(error)}`.trim();
    } finally {
      await this._completeMutation(true);
    }
  }

  _creationError(error) {
    const limit = Number(error?.translation_placeholders?.limit);
    const messages = {
      access_point_limit: this._text.accessPointLimitError,
      creator_limit: this._text.creatorLimitError,
    };
    if (error?.translation_domain === 'gate_pass' && Number.isInteger(limit) && limit > 0) {
      const message = messages[error.translation_key];
      if (typeof message === 'string') return message.replace('{limit}', String(limit));
    }
    return error?.message || '';
  }

  async _revoke(passId, label) {
    if (!window.confirm(this._text.confirmOne.replace('{label}', label))) return;
    this._loading = true;
    try {
      await this._hass.callWS({
        type: 'call_service', domain: 'gate_pass', service: 'revoke_pass',
        service_data: this._serviceData({ pass_id: passId }), return_response: true,
      });
      this._passes = this._passes.filter((item) => item.pass_id !== passId);
      this._error = '';
    } catch (error) {
      this._error = `${this._text.revokeError} ${error.message || ''}`.trim();
    } finally {
      await this._completeMutation(true);
    }
  }

  async _revokeAll() {
    if (!window.confirm(this._text.confirmAll)) return;
    this._loading = true;
    try {
      await this._hass.callWS({
        type: 'call_service', domain: 'gate_pass', service: 'revoke_all',
        service_data: this._serviceData(), return_response: true,
      });
      this._passes = [];
      this._error = '';
    } catch (error) {
      this._error = `${this._text.revokeError} ${error.message || ''}`.trim();
    } finally {
      await this._completeMutation(true);
    }
  }

  async _clearActivity() {
    if (!window.confirm(this._text.confirmClearActivity)) return;
    this._loading = true;
    try {
      await this._hass.callWS({
        type: 'call_service', domain: 'gate_pass', service: 'clear_activity',
        service_data: this._serviceData(), return_response: true,
      });
      this._activity = [];
      this._error = '';
    } catch (error) {
      this._error = `${this._text.clearActivityError} ${error.message || ''}`.trim();
    } finally {
      await this._completeMutation(true);
    }
  }

  async _exportActivity() {
    this._loading = true;
    try {
      const result = await this._hass.callWS({
        type: 'call_service', domain: 'gate_pass', service: 'export_activity',
        service_data: this._serviceData(), return_response: true,
      });
      const response = result?.response || {};
      const blob = new Blob(['\ufeff', response.csv || ''], { type: response.content_type || 'text/csv;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = response.filename || 'gate-pass-activity.csv';
      link.hidden = true;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      this._error = '';
    } catch (error) {
      this._error = `${this._text.exportError} ${error.message || ''}`.trim();
    } finally {
      await this._completeMutation(false);
    }
  }

  async _completeMutation(refresh) {
    this._loading = false;
    const shouldRefresh = refresh || this._refreshPending;
    this._refreshPending = false;
    if (shouldRefresh) await this._refresh();
  }

  _scheduleClear() {
    if (this._clearTimer) clearTimeout(this._clearTimer);
    this._clearTimer = setTimeout(() => this._closeResult(), COPY_CLEAR_MS);
  }

  _closeResult() {
    this._copyAttempt = null;
    this._notice = '';
    this._newPass = null;
    this._qrDataUrl = '';
    if (this._clearTimer) clearTimeout(this._clearTimer);
    this._clearTimer = null;
  }

  async _copy(url, notice = this._text.copied, automatic = false) {
    const attempt = Symbol();
    this._copyAttempt = attempt;
    let copied = false;
    try {
      await navigator.clipboard.writeText(url);
      copied = true;
    } catch {
      if (!automatic && this._copyAttempt === attempt && this._newPass?.guest_url === url) {
        const input = this.renderRoot?.querySelector('.result-url');
        if (input?.value === url) {
          input.select();
          try { copied = document.execCommand('copy'); } catch { /* Leave selected. */ }
        }
      }
    }
    if (this._copyAttempt !== attempt || this._newPass?.guest_url !== url) return;
    this._notice = copied ? notice : this._text.copyHint;
    if (copied) setTimeout(() => {
      if (this._copyAttempt === attempt) this._notice = '';
    }, 2500);
  }

  async _share(url) {
    const title = this._accessName || 'Gate Pass';
    const label = this._newPass?.label || title;
    const richData = { title, text: label, url };
    const textData = { title, text: `${label}\n${url}` };
    let shareData = null;
    if (navigator.share) {
      try {
        if (!navigator.canShare) shareData = textData;
        else if (navigator.canShare(richData)) shareData = richData;
        else if (navigator.canShare(textData)) shareData = textData;
      } catch (_) { /* use clipboard fallback */ }
    }
    if (shareData) {
      try {
        await navigator.share(shareData);
        return;
      } catch (error) {
        if (error?.name === 'AbortError') return;
      }
    }
    await this._copy(url, this._text.shareFallback);
  }

  _validFromForm(form) {
    const option = String(form.get('start_option') || 'now');
    if (option === 'now') return null;
    const start = new Date();
    if (option === 'two_hours') start.setTime(start.getTime() + 2 * 60 * 60 * 1000);
    else if (option === 'four_hours') start.setTime(start.getTime() + 4 * 60 * 60 * 1000);
    else if (option === 'tomorrow') start.setDate(start.getDate() + 1);
    else if (option === 'custom') {
      const custom = new Date(String(form.get('valid_from') || ''));
      if (Number.isNaN(custom.getTime())) throw new Error(this._text.invalidStart);
      return custom.toISOString();
    } else {
      throw new Error(this._text.invalidStart);
    }
    return start.toISOString();
  }

  _startOptionChanged(event) {
    this._startOption = event.currentTarget.value;
    if (this._startOption === 'custom' && !this._customStart) {
      const start = new Date(Date.now() + 2 * 60 * 60 * 1000);
      start.setMinutes(0, 0, 0);
      this._customStart = this._localDateTimeValue(start);
    }
  }

  _localDateTimeValue(date) {
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 16);
  }

  _defaultLabel() {
    const user = String(this._hass?.user?.name || '').trim();
    const template = String(this._config?.default_name || '').trim();
    if (template) {
      const value = template.replaceAll('{user}', user).trim();
      return value.slice(0, 80);
    }
    if (!user) return '';
    const prefix = this._hass?.language === 'de' ? 'Link von' : 'Link by';
    return `${prefix} ${user}`.slice(0, 80);
  }

  _labelFromTemplate(template) {
    const user = String(this._hass?.user?.name || '').trim();
    return String(template || '').replaceAll('{user}', user).trim().slice(0, 80);
  }

  _applyPreset(preset) {
    if (!this._permissions.can_create) return;
    this._view = 'active';
    this._showForm = true;
    this._draftLabel = this._labelFromTemplate(preset.label || preset.name) || this._defaultLabel();
    this._draftDuration = Number(preset.duration_hours);
    this._draftUses = Number(preset.max_uses);
    this._startOption = ['now', 'two_hours', 'four_hours', 'tomorrow'].includes(preset.start_option)
      ? preset.start_option : 'now';
    this._customStart = '';
  }

  _toggleForm() {
    if (!this._permissions.can_create) return;
    this._view = 'active';
    this._showForm = !this._showForm;
    if (this._showForm) {
      this._draftLabel = this._defaultLabel();
      this._draftDuration = Number(this._config.default_duration);
      this._draftUses = Number(this._config.default_max_uses);
    } else {
      this._draftLabel = null;
      this._draftDuration = null;
      this._draftUses = null;
    }
  }

  _cancelForm() {
    this._showForm = false;
    this._startOption = 'now';
    this._customStart = '';
    this._draftLabel = null;
    this._draftDuration = null;
    this._draftUses = null;
  }

  _remaining(iso) {
    const milliseconds = Math.max(0, new Date(iso).getTime() - Date.now());
    const minutes = Math.floor(milliseconds / 60000);
    const days = Math.floor(minutes / 1440);
    const hours = Math.floor((minutes % 1440) / 60);
    if (days) return `${days}${this._text.days} ${hours}${this._text.hours}`;
    if (hours) return `${hours}${this._text.hours} ${minutes % 60}${this._text.minutes}`;
    return `${minutes}${this._text.minutes}`;
  }

  _activePasses() {
    const now = Date.now();
    return this._passes.filter((pass) => {
      const expiresAt = new Date(pass.expires_at).getTime();
      const hasUses = pass.max_uses === 0 || pass.use_count < pass.max_uses;
      return pass.active !== false && Number.isFinite(expiresAt) && expiresAt > now && hasUses;
    });
  }

  render() {
    const t = this._text;
    const activePasses = this._activePasses();
    return html`
      <ha-card>
        <header>
          <div class="title-block"><ha-icon icon=${this._config?.icon || 'mdi:garage-variant'}></ha-icon><div><h2>${this._config?.title || this._accessName || t.title}</h2>${this._config?.title && this._accessName ? html`<p>${this._accessName}</p>` : ''}</div></div>
          <div class="header-actions">
            <ha-icon-button title=${t.refresh} @click=${this._refreshAll} .disabled=${this._loading}><ha-icon icon="mdi:refresh"></ha-icon></ha-icon-button>
            ${this._permissions.can_create ? html`<ha-button appearance="accent" @click=${this._toggleForm}><ha-icon icon="mdi:plus" slot="start"></ha-icon>${t.create}</ha-button>` : ''}
          </div>
        </header>

        ${!this._config?.access_point && this._accessPoints.length > 1 ? html`
          <label class="access-selector"><span>${t.accessPoint}</span><select .value=${this._selectedAccessPoint} @change=${this._accessPointChanged}>
            ${this._accessPoints.map((item) => html`<option value=${item.config_entry_id}>${item.access_name}</option>`)}
          </select></label>
        ` : ''}

        ${this._permissions.can_create && this._config?.presets?.length ? html`
          <div class="presets"><span>${t.presets}</span><div>
            ${this._config.presets.map((preset) => html`<button type="button" @click=${() => this._applyPreset(preset)}>${preset.name || preset.label || t.create}</button>`)}
          </div></div>
        ` : ''}

        ${this._error ? html`<div class="banner error">${this._error}</div>` : ''}
        ${this._notice ? html`<div role="status" class="banner notice">${this._notice}</div>` : ''}
        ${this._showForm ? this._renderForm(t) : ''}
        ${this._newPass ? this._renderResult(t) : ''}

        <nav class="tabs" aria-label=${t.title}>
          <button type="button" class=${this._view === 'active' ? 'tab active' : 'tab'} aria-pressed=${this._view === 'active'} @click=${() => { this._view = 'active'; }}>
            <ha-icon icon="mdi:ticket-confirmation-outline"></ha-icon><span>${t.active}</span><strong>${activePasses.length}</strong>
          </button>
          <button type="button" class=${this._view === 'activity' ? 'tab active' : 'tab'} aria-pressed=${this._view === 'activity'} @click=${() => { this._view = 'activity'; }}>
            <ha-icon icon="mdi:history"></ha-icon><span>${t.activity}</span><strong>${this._activity.length}</strong>
          </button>
        </nav>

        ${this._view === 'active' ? html`
          <section>
            <div class="section-heading"><h3>${t.active}</h3>${this._permissions.can_manage && activePasses.length ? html`<ha-button class="danger" @click=${this._revokeAll}>${t.revokeAll}</ha-button>` : ''}</div>
            ${activePasses.length ? activePasses.map((pass) => this._renderPass(pass, t)) : html`<div class="empty"><ha-icon icon="mdi:ticket-outline"></ha-icon><span>${t.noPasses}</span></div>`}
          </section>
        ` : html`
          <section>
            <div class="section-heading"><h3>${t.activity}</h3>${this._permissions.can_manage && this._activity.length ? html`<div class="section-actions"><ha-button @click=${this._exportActivity}><ha-icon icon="mdi:download" slot="start"></ha-icon>${t.exportActivity}</ha-button><ha-button class="danger" @click=${this._clearActivity}>${t.clearActivity}</ha-button></div>` : ''}</div>
            ${this._activity.length ? this._activity.map((item) => this._renderActivity(item, t)) : html`<div class="empty"><ha-icon icon="mdi:history"></ha-icon><span>${t.noActivity}</span></div>`}
          </section>
        `}
      </ha-card>
    `;
  }

  _renderForm(t) {
    const language = this._hass?.language === 'de' ? 'de' : 'en';
    const maxDuration = Number(this._creationLimits?.max_duration_hours) || 720;
    const maxUses = Number(this._creationLimits?.max_uses) || 1000;
    const allowUnlimited = this._creationLimits?.allow_unlimited_uses !== false;
    const activeLimit = Number(this._creationLimits?.max_active_passes);
    const activeLimitHint = Number.isInteger(activeLimit) && activeLimit > 0
      ? (this._creationLimits.restricted ? t.creatorActiveLimitHint : t.activeLimitHint)
        .replace('{count}', String(this._activePasses().length))
        .replace('{limit}', String(activeLimit))
      : '';
    const durationValue = Number(this._draftDuration ?? this._config.default_duration);
    const usesValue = Number(this._draftUses ?? this._config.default_max_uses);
    const configuredDuration = Number.isFinite(durationValue) && durationValue >= 0.1
      ? Math.min(durationValue, maxDuration) : Math.min(1, maxDuration);
    const finiteUses = Number.isInteger(usesValue) && usesValue > 0
      ? Math.min(usesValue, maxUses) : 1;
    const configuredUses = usesValue === 0 && allowUnlimited ? 0 : finiteUses;
    const durations = DURATION_OPTIONS[language].filter(([value]) => value <= maxDuration);
    const uses = USE_OPTIONS[language].filter(([value]) => (
      value === 0 ? allowUnlimited : value <= maxUses
    ));
    if (!durations.some(([value]) => value === configuredDuration)) {
      durations.push([configuredDuration, `${configuredDuration} h`]);
      durations.sort(([left], [right]) => left - right);
    }
    if (!uses.some(([value]) => value === configuredUses)) {
      const unlimitedIndex = uses.findIndex(([value]) => value === 0);
      const insertAt = unlimitedIndex === -1 ? uses.length : unlimitedIndex;
      uses.splice(insertAt, 0, [configuredUses, String(configuredUses)]);
    }
    const startOptions = [
      ['now', t.startNow], ['two_hours', t.startTwoHours],
      ['four_hours', t.startFourHours], ['tomorrow', t.startTomorrow],
      ['custom', t.startCustom],
    ];
    return html`
      <form @submit=${this._createPass}>
        ${activeLimitHint ? html`<p class="capacity-hint">${activeLimitHint}</p>` : ''}
        <label><span>${t.label}</span><input name="label" maxlength="80" .value=${this._draftLabel ?? this._defaultLabel()} @input=${(event) => { this._draftLabel = event.currentTarget.value; }} placeholder=${t.labelPlaceholder} required></label>
        <div class="form-grid">
          <label><span>${t.duration}</span><select name="duration_hours" .value=${String(configuredDuration)} @change=${(event) => { this._draftDuration = Number(event.currentTarget.value); }} required>${durations.map(([value, label]) => html`<option value=${String(value)} .selected=${value === configuredDuration}>${label}</option>`)}</select></label>
          <label><span>${t.uses}</span><select name="max_uses" .value=${String(configuredUses)} @change=${(event) => { this._draftUses = Number(event.currentTarget.value); }} aria-description=${t.unlimited} required>${uses.map(([value, label]) => html`<option value=${String(value)} .selected=${value === configuredUses}>${label}</option>`)}</select></label>
          <label class="full-width"><span>${t.validFrom}</span><select name="start_option" .value=${this._startOption} @change=${this._startOptionChanged} required>${startOptions.map(([value, label]) => html`<option value=${value} .selected=${value === this._startOption}>${label}</option>`)}</select></label>
          ${this._startOption === 'custom' ? html`<label class="full-width"><span>${t.customStart}</span><input name="valid_from" type="datetime-local" min=${this._localDateTimeValue(new Date())} .value=${this._customStart} @change=${(event) => { this._customStart = event.currentTarget.value; }} required></label>` : ''}
        </div>
        <div class="form-actions"><ha-button variant="neutral" appearance="filled" type="button" @click=${this._cancelForm}>${t.cancel}</ha-button><ha-button appearance="accent" type="submit" .disabled=${this._loading}>${t.submit}</ha-button></div>
      </form>
    `;
  }

  _renderResult(t) {
    const scheduled = this._newPass.valid_from
      && new Date(this._newPass.valid_from).getTime() > Date.now() + 60000;
    return html`
      <section class="result">
        <div class="result-heading"><h3>${t.created}</h3><ha-icon-button title=${t.close} @click=${this._closeResult}><ha-icon icon="mdi:close"></ha-icon></ha-icon-button></div>
        ${this._qrDataUrl ? html`<img src=${this._qrDataUrl} alt=${t.qrAlt}>` : ''}
        ${scheduled ? html`<p class="result-start"><ha-icon icon="mdi:clock-outline"></ha-icon>${t.validFrom}: ${new Date(this._newPass.valid_from).toLocaleString()}</p>` : ''}
        <p class="secret-hint">${t.secretHint}</p>
        <input class="result-url" .value=${this._newPass.guest_url || ''} readonly>
        <div class="result-actions"><ha-button appearance="accent" @click=${() => this._copy(this._newPass.guest_url)}><ha-icon icon="mdi:content-copy" slot="start"></ha-icon>${t.copy}</ha-button><ha-button variant="neutral" appearance="filled" @click=${() => this._share(this._newPass.guest_url)}><ha-icon icon="mdi:share-variant" slot="start"></ha-icon>${t.share}</ha-button></div>
      </section>
    `;
  }

  _renderPass(pass, t) {
    const limit = pass.max_uses === 0 ? '∞' : `${pass.use_count}/${pass.max_uses}`;
    const scheduled = pass.valid_from && new Date(pass.valid_from).getTime() > Date.now();
    const timing = scheduled
      ? `${t.starts} ${this._remaining(pass.valid_from)}`
      : `${t.expires} ${this._remaining(pass.expires_at)}`;
    return html`
      <div class="pass-row">
        <div class="pass-icon"><ha-icon icon="mdi:ticket-confirmation-outline"></ha-icon></div>
        <div class="pass-info"><strong>${pass.label}</strong><span>${timing} · ${limit} ${t.used}</span></div>
        ${this._permissions.can_revoke ? html`<ha-icon-button title=${t.revoke} @click=${() => this._revoke(pass.pass_id, pass.label)} .disabled=${this._loading}><ha-icon icon="mdi:delete-outline"></ha-icon></ha-icon-button>` : ''}
      </div>
    `;
  }

  _activityLabel(item, t) {
    const eventLabels = {
      created: t.activityCreated,
      used: t.activityUsed,
      revoked: t.activityRevoked,
      command_sent: t.activitySent,
      partial: t.activityPartial,
      unconfirmed: t.activityUnconfirmed,
    };
    const outcomeLabels = {
      command_sent: t.activitySent,
      target_unconfirmed: t.activityTargetUnconfirmed,
      movement_unconfirmed: t.activityMovementUnconfirmed,
      feedback_unavailable: t.activityFeedbackUnavailable,
      feedback_inconsistent: t.activityFeedbackInconsistent,
      action_failed: t.activityActionFailed,
      service_timeout: t.activityServiceTimeout,
      cancelled: t.activityVerificationCancelled,
    };
    if (item.confirmed === true) {
      outcomeLabels.motion_confirmed = t.activityMotionConfirmed;
      if (item.completed === true) {
        outcomeLabels.opened = t.activityOpened;
        outcomeLabels.closed = t.activityClosed;
      }
    }
    const detail = outcomeLabels[item.outcome];
    if (detail && ['used', 'partial', 'unconfirmed', 'command_sent'].includes(item.event_type)) {
      return item.confirmed === true && item.completed !== true && item.outcome !== 'motion_confirmed'
        ? `${t.activityMotionConfirmed} · ${detail}` : detail;
    }
    return eventLabels[item.event_type] || t.activityUnknown;
  }

  _renderActivity(item, t) {
    const eventIcons = {
      created: 'mdi:ticket-plus-outline',
      used: 'mdi:check-circle-outline',
      revoked: 'mdi:ticket-remove-outline',
      command_sent: 'mdi:send-outline',
      partial: 'mdi:progress-alert',
      unconfirmed: 'mdi:alert-circle-outline',
    };
    const occurredAt = new Date(item.occurred_at);
    const time = Number.isNaN(occurredAt.getTime()) ? '' : occurredAt.toLocaleString();
    return html`
      <div class="activity-row">
        <div class="pass-icon"><ha-icon icon=${eventIcons[item.event_type] || 'mdi:history'}></ha-icon></div>
        <div class="pass-info"><strong>${item.label}</strong><span>${this._activityLabel(item, t)}${time ? ` · ${time}` : ''}</span></div>
      </div>
    `;
  }

  getCardSize() {
    const visibleRows = this._view === 'activity' ? this._activity.length : this._activePasses().length;
    return 3 + Math.max(1, visibleRows) + (this._newPass ? 4 : 0) + (this._showForm ? 3 : 0);
  }

  static getConfigElement() { return document.createElement('gate-pass-card-editor'); }

  static getStubConfig() {
    return {
      title: '', icon: 'mdi:garage-variant', default_name: '',
      default_duration: 1, default_max_uses: 1, presets: [],
    };
  }

  static styles = css`
    :host { display:block; min-width:0; }
    *, *::before, *::after { box-sizing:border-box; }
    ha-card { padding:16px; color:var(--primary-text-color); min-width:0; }
    header { display:flex; align-items:center; justify-content:space-between; gap:12px; padding-bottom:14px; border-bottom:1px solid var(--divider-color); }
    .title-block, .header-actions, .section-heading, .section-actions, .result-heading, .result-actions, .form-actions { display:flex; align-items:center; }
    .title-block { gap:10px; min-width:0; } .title-block > ha-icon { color:var(--primary-color); --mdc-icon-size:28px; }
    h2, h3, p { margin:0; } h2 { font-size:1.15rem; } h3 { font-size:.95rem; }
    .title-block p { color:var(--secondary-text-color); font-size:.78rem; margin-top:2px; }
    .header-actions { gap:6px; flex-wrap:wrap; justify-content:flex-end; }
    .access-selector { display:grid; grid-template-columns:auto minmax(0,1fr); align-items:center; gap:10px; margin-top:14px; }
    .access-selector > span, .presets > span { margin:0; color:var(--secondary-text-color); font-size:.78rem; }
    .presets { margin-top:14px; }
    .presets > div { display:flex; gap:8px; overflow-x:auto; padding:6px 0 2px; }
    .presets button { flex:0 0 auto; min-height:38px; padding:7px 11px; border:1px solid var(--divider-color); border-radius:6px; background:var(--secondary-background-color); color:var(--primary-text-color); font:inherit; font-size:.82rem; cursor:pointer; letter-spacing:0; }
    .tabs { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); margin-top:14px; border-bottom:1px solid var(--divider-color); }
    .tab { min-width:0; min-height:44px; display:flex; align-items:center; justify-content:center; gap:7px; padding:8px 10px; border:0; border-bottom:3px solid transparent; background:transparent; color:var(--secondary-text-color); font:inherit; font-size:.82rem; font-weight:600; line-height:1.2; cursor:pointer; letter-spacing:0; }
    .tab.active { color:var(--primary-color); border-bottom-color:var(--primary-color); }
    .tab ha-icon { --mdc-icon-size:19px; flex:0 0 auto; }
    .tab span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .tab strong { min-width:22px; height:22px; display:inline-grid; place-items:center; padding:0 6px; border-radius:8px; background:var(--secondary-background-color); color:var(--primary-text-color); font-size:.72rem; }
    section { padding-top:16px; } .section-heading { justify-content:space-between; gap:8px; margin-bottom:8px; } .section-actions { gap:4px; flex-wrap:wrap; justify-content:flex-end; }
    form, .result { margin-top:14px; padding:14px 0 16px; border-bottom:1px solid var(--divider-color); }
    label { display:block; min-width:0; } label span { display:block; color:var(--secondary-text-color); font-size:.78rem; margin-bottom:5px; }
    input, select { display:block; width:100%; min-width:0; height:44px; padding:8px 10px; border:1px solid var(--divider-color); border-radius:6px; background:var(--card-background-color); color:var(--primary-text-color); font:inherit; letter-spacing:0; }
    select { cursor:pointer; }
    .form-grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:10px; margin-top:10px; min-width:0; }
    .full-width { grid-column:1 / -1; }
    .form-actions, .result-actions { justify-content:flex-end; gap:8px; margin-top:12px; }
    .pass-row { display:grid; grid-template-columns:38px minmax(0,1fr) 44px; align-items:center; gap:8px; min-height:58px; border-bottom:1px solid var(--divider-color); }
    .activity-row { display:grid; grid-template-columns:38px minmax(0,1fr); align-items:center; gap:8px; min-height:58px; border-bottom:1px solid var(--divider-color); }
    .activity-row:last-child { border-bottom:0; }
    .pass-row:last-child { border-bottom:0; } .pass-icon { width:34px; height:34px; display:grid; place-items:center; border-radius:6px; background:var(--secondary-background-color); color:var(--primary-color); }
    .pass-info { min-width:0; } .pass-info strong, .pass-info span { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .pass-info strong { font-size:.9rem; } .pass-info span { color:var(--secondary-text-color); font-size:.76rem; margin-top:3px; }
    .empty { min-height:90px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:8px; color:var(--secondary-text-color); }
    .empty ha-icon { --mdc-icon-size:28px; }
    .result { text-align:center; } .result-heading { justify-content:space-between; } .result img { width:220px; height:220px; max-width:100%; margin:12px auto; display:block; background:#fff; padding:6px; border:1px solid var(--divider-color); border-radius:6px; }
    .secret-hint { color:var(--secondary-text-color); font-size:.78rem; margin-bottom:8px; }
    .result-start { display:flex; align-items:center; justify-content:center; gap:6px; color:var(--primary-text-color); font-size:.82rem; margin-bottom:8px; }
    .result-start ha-icon { --mdc-icon-size:18px; color:var(--primary-color); }
    .result-url { font-size:.76rem; }
    .banner { margin-top:12px; padding:9px 11px; border-radius:6px; font-size:.82rem; } .banner.error { background:var(--error-color); color:#fff; } .banner.notice { background:var(--success-color,#2e7d32); color:#fff; }
    .capacity-hint { margin:0; color:var(--secondary-text-color); font-size:.82rem; }
    .danger { color:var(--error-color); }
    @media (max-width:520px) {
      header { align-items:stretch; flex-direction:column; }
      .header-actions { width:100%; justify-content:space-between; flex-wrap:nowrap; }
      .header-actions ha-button { flex:1; }
      .access-selector { grid-template-columns:minmax(0,1fr); gap:5px; }
      .form-grid { grid-template-columns:minmax(0,1fr); }
      .form-actions, .result-actions { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); }
      .form-actions ha-button, .result-actions ha-button { width:100%; }
    }
    @media (max-width:380px) {
      .tab { min-height:52px; gap:4px; padding-inline:4px; }
      .tab span { white-space:normal; line-height:1.1; }
    }
  `;
}

class GatePassCardEditor extends LitElement {
  static properties = {
    hass: { attribute: false },
    _config: { state: true },
    _accessPoints: { state: true },
  };

  constructor() {
    super();
    this._accessPoints = [];
    this._accessLoadStarted = false;
  }

  setConfig(config) {
    this._config = { ...config };
    if (!Array.isArray(this._config.presets)) this._config.presets = [];
  }

  updated(changedProperties) {
    if (changedProperties.has('hass') && this.hass && !this._accessLoadStarted) {
      this._accessLoadStarted = true;
      this._loadAccessPoints();
    }
  }

  async _loadAccessPoints() {
    try {
      const result = await this.hass.callWS({
        type: 'call_service', domain: 'gate_pass', service: 'list_access_points', return_response: true,
      });
      this._accessPoints = result?.response?.access_points || [];
    } catch (_) {
      this._accessPoints = [];
    }
  }

  _emit(config) {
    this._config = config;
    this.dispatchEvent(new CustomEvent('config-changed', {
      detail: { config }, bubbles: true, composed: true,
    }));
  }

  _valueChanged(event) {
    const config = { ...this._config };
    const key = event.currentTarget.dataset.configKey;
    const value = event.currentTarget.value.trim();
    if (['default_duration', 'default_max_uses'].includes(key)) config[key] = Number(value);
    else if (value) config[key] = value;
    else delete config[key];
    this._emit(config);
  }

  _addPreset() {
    const t = TEXT[this.hass?.language === 'de' ? 'de' : 'en'];
    const presets = [...(this._config.presets || []), {
      name: t.create,
      label: '',
      duration_hours: Number(this._config.default_duration || 1),
      max_uses: Number(this._config.default_max_uses ?? 1),
      start_option: 'now',
    }];
    this._emit({ ...this._config, presets });
  }

  _presetChanged(index, event) {
    const presets = (this._config.presets || []).map((preset) => ({ ...preset }));
    const key = event.currentTarget.dataset.presetKey;
    const value = event.currentTarget.value;
    presets[index][key] = ['duration_hours', 'max_uses'].includes(key) ? Number(value) : value;
    this._emit({ ...this._config, presets });
  }

  _removePreset(index) {
    const presets = (this._config.presets || []).filter((_, itemIndex) => itemIndex !== index);
    const config = { ...this._config };
    if (presets.length) config.presets = presets;
    else delete config.presets;
    this._emit(config);
  }

  render() {
    if (!this._config) return html``;
    const t = TEXT[this.hass?.language === 'de' ? 'de' : 'en'];
    const language = this.hass?.language === 'de' ? 'de' : 'en';
    const durations = DURATION_OPTIONS[language];
    const uses = USE_OPTIONS[language];
    const startOptions = [
      ['now', t.startNow], ['two_hours', t.startTwoHours],
      ['four_hours', t.startFourHours], ['tomorrow', t.startTomorrow],
    ];
    return html`
      <div class="editor-grid">
        <label>
          <span>${t.accessPoint}</span>
          <select data-config-key="access_point" .value=${this._config.access_point || ''} @change=${this._valueChanged}>
            <option value="">${t.chooseInCard}</option>
            ${this._accessPoints.map((item) => html`<option value=${item.config_entry_id}>${item.access_name}</option>`)}
          </select>
        </label>
        <label>
          <span>${t.cardTitle}</span>
          <input data-config-key="title" .value=${this._config.title || ''} placeholder=${t.cardTitlePlaceholder} @change=${this._valueChanged}>
        </label>
        <label>
          <span>${t.cardIcon}</span>
          <div class="icon-input"><ha-icon icon=${this._config.icon || 'mdi:garage-variant'}></ha-icon><input data-config-key="icon" .value=${this._config.icon || ''} placeholder=${t.cardIconPlaceholder} @change=${this._valueChanged}></div>
        </label>
        <label>
          <span>${t.defaultName}</span>
          <input data-config-key="default_name" maxlength="80" .value=${this._config.default_name || ''} placeholder=${t.defaultNamePlaceholder} @change=${this._valueChanged}>
        </label>
        <div class="defaults-grid">
          <label><span>${t.defaultDuration}</span><select data-config-key="default_duration" .value=${String(this._config.default_duration || 1)} @change=${this._valueChanged}>${durations.map(([value, label]) => html`<option value=${value}>${label}</option>`)}</select></label>
          <label><span>${t.defaultUses}</span><select data-config-key="default_max_uses" .value=${String(this._config.default_max_uses ?? 1)} @change=${this._valueChanged}>${uses.map(([value, label]) => html`<option value=${value}>${label}</option>`)}</select></label>
        </div>
        <section class="preset-editor">
          <div class="editor-heading"><strong>${t.presets}</strong><ha-button appearance="accent" @click=${this._addPreset}><ha-icon icon="mdi:plus" slot="start"></ha-icon>${t.addPreset}</ha-button></div>
          ${(this._config.presets || []).map((preset, index) => html`
            <div class="preset-row">
              <label><span>${t.presetName}</span><input data-preset-key="name" maxlength="40" .value=${preset.name || ''} @change=${(event) => this._presetChanged(index, event)}></label>
              <label><span>${t.presetLabel}</span><input data-preset-key="label" maxlength="80" .value=${preset.label || ''} placeholder=${t.defaultNamePlaceholder} @change=${(event) => this._presetChanged(index, event)}></label>
              <label><span>${t.duration}</span><select data-preset-key="duration_hours" .value=${String(preset.duration_hours || 1)} @change=${(event) => this._presetChanged(index, event)}>${durations.map(([value, label]) => html`<option value=${value}>${label}</option>`)}</select></label>
              <label><span>${t.uses}</span><select data-preset-key="max_uses" .value=${String(preset.max_uses ?? 1)} @change=${(event) => this._presetChanged(index, event)}>${uses.map(([value, label]) => html`<option value=${value}>${label}</option>`)}</select></label>
              <label class="preset-start"><span>${t.presetStart}</span><select data-preset-key="start_option" .value=${preset.start_option || 'now'} @change=${(event) => this._presetChanged(index, event)}>${startOptions.map(([value, label]) => html`<option value=${value}>${label}</option>`)}</select></label>
              <ha-icon-button title=${t.removePreset} @click=${() => this._removePreset(index)}><ha-icon icon="mdi:delete-outline"></ha-icon></ha-icon-button>
            </div>
          `)}
        </section>
      </div>
    `;
  }

  static styles = css`
    :host { display:block; padding:8px 0; }
    *, *::before, *::after { box-sizing:border-box; }
    .editor-grid { display:grid; gap:12px; }
    label, label span, input, select { display:block; width:100%; }
    label span { color:var(--secondary-text-color); font-size:.875rem; margin-bottom:6px; }
    input, select { min-width:0; height:44px; padding:8px 10px; border:1px solid var(--divider-color); border-radius:6px; background:var(--card-background-color); color:var(--primary-text-color); font:inherit; letter-spacing:0; }
    .icon-input { display:grid; grid-template-columns:44px minmax(0,1fr); align-items:center; }
    .icon-input ha-icon { width:44px; color:var(--primary-color); }
    .icon-input input { border-start-start-radius:0; border-end-start-radius:0; }
    .defaults-grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:10px; }
    .preset-editor { padding-top:12px; border-top:1px solid var(--divider-color); }
    .editor-heading { display:flex; align-items:center; justify-content:space-between; gap:8px; }
    .preset-row { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr) 44px; gap:10px; align-items:end; padding:12px 0; border-bottom:1px solid var(--divider-color); }
    .preset-start { grid-column:1 / 3; }
    @media (max-width:520px) {
      .defaults-grid, .preset-row { grid-template-columns:minmax(0,1fr); }
      .preset-start { grid-column:auto; }
      .preset-row ha-icon-button { justify-self:end; }
    }
  `;
}

if (!customElements.get('gate-pass-card-editor')) customElements.define('gate-pass-card-editor', GatePassCardEditor);
if (!customElements.get('gate-pass-card')) customElements.define('gate-pass-card', GatePassCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: 'gate-pass-card', name: 'Gate Pass', description: 'Temporary links for preconfigured Home Assistant access actions', preview: false,
});

// Separate card so residents never need access to guest management.
class GatePassArrivalCard extends LitElement {
  static get properties() {
    return { points: {state:true}, busy: {state:true}, message: {state:true}, draft: {state:true}, selected: {state:true} };
  }

  static getStubConfig() { return {}; }

  setConfig(config) { this.fixed = config.access_point; }

  set hass(value) {
    const changed = this._hass?.user?.id !== value.user?.id || this._hass?.connection !== value.connection;
    this._hass = value;
    if (changed) {
      this.points = [];
      this.selected = '';
      this.request();
    }
  }

  get de() { return this._hass?.language?.startsWith('de'); }
  targetName(key) {
    return this.point?.targets?.[key] || this.point?.name || key;
  }

  get point() { return this.points?.find(p => p.config_entry_id === this.selected); }

  select(id) {
    this.selected = id;
    this.message = '';
    const saved = this.point?.rule || {};
    const only = this.point?.devices?.length === 1 && !saved.phone ? this.point.devices[0] : null;
    this.draft = {targets:['primary'],phone:'',enabled:false,android_auto:false,notify:false,start:'00:00',end:'00:00',cooldown:10,...saved};
    if (only) this.draft = {...this.draft,phone:only.id,enabled:false,android_auto:only.auto,notify:only.notify};
    if (!this.point?.devices?.some(item=>item.id===this.draft.phone)) this.draft.enabled=false;
  }

  async request(data = {}) {
    const serial = this.serial = (this.serial || 0) + 1;
    this.busy = true;
    this.message = '';
    try {
      const result = await this._hass.callWS({type:'call_service',domain:'gate_pass',service:'resident_settings',service_data:data,return_response:true});
      if (serial !== this.serial) return;
      this.points = (result.response?.points || []).filter(p => !this.fixed || p.config_entry_id === this.fixed);
      this.select(this.point ? this.selected : this.points[0]?.config_entry_id);
      if (data.config_entry_id) this.message = this.de ? 'Gespeichert' : 'Saved';
    } catch (error) {
      if (serial === this.serial) this.message = error.message || (this.de ? 'Anfrage fehlgeschlagen' : 'Request failed');
    } finally {
      if (serial === this.serial) this.busy = false;
    }
  }

  save(event) {
    event.preventDefault();
    const {phone,enabled,android_auto,notify,start,end,cooldown,targets} = this.draft;
    const multi = Object.keys(this.point?.targets || {}).length > 1;
    if (multi && (!targets.length || !targets.every(key=>Object.hasOwn(this.point.targets, key)))) return;
    const chosen = targets.map(key=>this.targetName(key)).join(', ');
    if (enabled && !window.confirm(this.de ? 'Bei Ankunft automatisch öffnen? ' + chosen : 'Open on arrival? ' + chosen)) return;
    return this.request({config_entry_id:this.selected,phone,enabled,android_auto,notify,start,end,cooldown:Number(cooldown),...(multi ? {targets} : {})});
  }

  render() {
    const de = this.de, p = this.point, d = this.draft;
    const device = p?.devices.find(item => item.id === d.phone);
    const set = (key,value) => { this.draft = {...d,[key]:value}; };
    const check = (key,title,available=true) => html`<label class="row"><input type="checkbox" .checked=${d[key]} ?disabled=${!available && !d[key]} @change=${e=>set(key,e.target.checked)}>${title}</label>`;
    return html`<ha-card .header=${de?'Meine Torautomatik':'My gate arrivals'}>
      <div class="card-content">
        <strong>${this._hass?.user?.name}</strong>
        ${p ? html`<form @submit=${this.save}><fieldset ?disabled=${this.busy}>
          <label>${de?'Zugangspunkt':'Access point'}
            <select @change=${e=>this.select(e.target.value)}>${this.points.map(item=>html`<option value=${item.config_entry_id} .selected=${item===p}>${item.name}</option>`)}</select>
          </label>
          ${Object.keys(p.targets || {}).length > 1 ? html`<strong>${de?'Bei Ankunft öffnen':'Open on arrival'}</strong>
            <div class="targets">${Object.keys(p.targets).map(key=>html`<label class="row"><input type="checkbox" .checked=${d.targets.includes(key)}
              @change=${e=>set('targets',e.target.checked?[...d.targets,key]:d.targets.filter(k=>k!==key))}>${this.targetName(key)}</label>`)}</div>
            <small>${!d.targets.length ? (de?'Mindestens ein Tor auswählen.':'Select at least one gate.') : (de?'Die Tore öffnen unabhängig voneinander. Ist ein Tor blockiert, können die anderen trotzdem öffnen.':'Selected gates open independently. If one is blocked, the others can still open.')}</small>` : ''}
          <small>${de?'Zone':'Zone'} · ${this._hass?.states?.[p.zone]?.attributes?.friendly_name || p.zone}</small>
          <label>Smartphone<select @change=${e=>{const next=p.devices.find(item=>item.id===e.target.value);this.draft={...d,phone:e.target.value,enabled:false,android_auto:!!next?.auto,notify:!!next?.notify}}}>
            <option value="" .selected=${!device}>${de?'Handy auswählen':'Select phone'}</option>
            ${p.devices.map(item=>html`<option value=${item.id} .selected=${device===item}>${item.name} · ${item.id.slice(-5)}</option>`)}
          </select></label>
          ${!device ? html`<small>${de?'Companion-App mit eigenem Konto anmelden und Standort freigeben.':'Sign into Companion with your account and allow location access.'}</small>` : ''}
          ${check('enabled',de?'Beim Ankommen öffnen':'Open on arrival',!!device)}
          ${check('android_auto',de?'Nur mit Android Auto':'Require Android Auto',!!device?.auto)}
          ${check('notify',de?'Handy benachrichtigen':'Notify phone',!!device?.notify)}
          <div class="row">${['start','end'].map((key,i)=>html`<label>${(de?['Von','Bis']:['From','Until'])[i]}<input required type="time" .value=${d[key]} @change=${e=>set(key,e.target.value)}></label>`)}</div>
          <small>${de?'Gleiche Zeiten gelten ganztägig.':'Equal times mean all day.'}</small>
          <label>${de?'Sperrzeit (Minuten)':'Cooldown (minutes)'}<input type="number" min="1" max="1440" required .value=${String(d.cooldown)} @change=${e=>set('cooldown',e.target.value)}></label>
          ${p.last_attempt?html`<small>${de?'Letzter Versuch':'Last attempt'} · ${new Date(p.last_attempt*1000).toLocaleString()}</small>`:''}
          <button type="submit" ?disabled=${!d.targets.length || (d.enabled && (!device || (d.android_auto&&!device.auto) || (d.notify&&!device.notify)))}>${de?'Speichern':'Save'}</button>
        </fieldset></form>` : this.busy ? '…' : de?'Dieses Konto hat keine persönliche Torautomatik. Bitte mit dem eigenen Bewohnerkonto anmelden.':'No access granted.'}
        <div role="status">${this.message}</div>
        <button class="reload" ?disabled=${this.busy} @click=${()=>this.request()}>${de?'Neu laden':'Reload'}</button>
      </div></ha-card>`;
  }

  static styles = css`
    fieldset,label { display:grid; gap:8px; border:0; margin:0; padding:0; min-width:0 }
    .targets {display:flex; gap:12px;flex-wrap:wrap}
    .targets label {gap:6px; font-size:14px}
    fieldset { gap:14px; margin-top:12px }
    strong { display:block; margin-bottom:8px }
    button[type=submit] {background:var(--primary-color);color:var(--text-primary-color)}
    small { color:var(--secondary-text-color) }
    .row { display:flex; align-items:center; gap:12px; flex-wrap:wrap }
    .row label { flex:1 }
    input,select,button { font:inherit; min-width:0; padding:10px; border-radius:8px; border:1px solid var(--divider-color); background:var(--card-background-color); color:inherit }
    input[type=checkbox] { width:20px; height:20px; accent-color:var(--primary-color) }
    button { cursor:pointer; background:var(--primary-color); color:var(--text-primary-color) }
    button:disabled { opacity:.5 }
    .reload { background:none; color:var(--primary-color); margin-top:10px }
    [role=status] { margin-top:12px }
  `;
}
if (!customElements.get('gate-pass-arrival-card')) customElements.define('gate-pass-arrival-card',GatePassArrivalCard);
window.customCards.push({type:'gate-pass-arrival-card',name:'Gate Pass · Meine Torautomatik',description:'Personal Companion App arrival settings',preview:false});
