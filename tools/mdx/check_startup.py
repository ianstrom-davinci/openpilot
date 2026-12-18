"""Test the passive MDX app path. No entry point, device or live transport.

The ARM verification job supplies the packaged modules inside an isolated
container. Only a fresh temporary parameter store and synthetic inputs are used.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch


def exercise(card, cruise_ext, run_migration, fixture_cls, encode):
  from opendbc.car.honda.radar_interface import RadarInterface

  class Inputs(dict):
    frame = -1
    seen = {'onroadEvents': True}

    def update(self, timeout):
      assert timeout == 0
      self.frame += 1

    def all_checks(self, services):
      assert services == ['carControl']
      return False

  counts = {'starts': 0, 'refused': 0, 'steps': 0, 'reports': 0}

  def check_one(alpha, mode):
    with TemporaryDirectory() as tmp:
      params = card.Params(tmp)
      assert Path(params.get_param_path('ControlsReady')).resolve().is_relative_to(Path(tmp).resolve())
      params.put_bool('AlphaLongitudinalEnabled', alpha, block=True)
      params.put_bool('OpenpilotEnabledToggle', True, block=True)
      params.put('LongitudinalPersonality', 0, block=True)
      params.put('OnroadScreenOffBrightness', 2, block=True)
      params.put('OnroadScreenOffTimer', 333, block=True)
      for _ in range(2):
        run_migration(params)
        assert params.get('OnroadScreenOffBrightness') == 3 and params.get('OnroadScreenOffTimer') == 15
        assert params.get('LongitudinalPersonality') == 0 and params.get_bool('AlphaLongitudinalEnabled') == alpha
      params.put_bool('ControlsReady', mode != 'clean', block=True)
      put_bool = params.put_bool
      writes = []

      def checked_bool(key, value, block=False):
        writes.append((key, value, block))
        assert key == 'ControlsReady' and value is False and block
        if mode != 'failed_clear':
          put_bool(key, value, block=block)

      def sync_put(key, value, block=False):
        assert not params.get_bool('ControlsReady')
        put(key, value, block=True)  # no asynchronous writes left at test teardown

      put = params.put
      fixture = fixture_cls(alpha)
      ci = fixture.ci
      ri = RadarInterface(ci.CP, ci.CP_SP)
      trap = Mock(side_effect=AssertionError('unexpected live or controller call'))
      sm = Inputs(onroadEvents=[], carControl=card.car.CarControl.new_message(),
                  carControlSP=card.custom.CarControlSP.new_message(), longitudinalPlanSP=card.custom.LongitudinalPlanSP.new_message())
      messages = []

      def receive(key, message):
        assert key in {'carParams', 'carParamsSP', 'carState', 'carStateSP', 'carOutput', 'radarTracks'}
        with card.log.Event.from_bytes(message.to_bytes()) as event:
          assert event.which() == key
          if key == 'carState':
            assert event.valid and event.carState.canValid
            assert event.carState.accFaulted == (sm.frame in (1, 2))
            assert event.carState.cruiseState.available != event.carState.accFaulted
          if key == 'carOutput':
            assert not event.valid and event.carOutput.actuatorsOutput.accel == 0 and event.carOutput.actuatorsOutput.torque == 0
          if key == 'carParams':
            assert event.carParams.passive and event.carParams.dashcamOnly
        messages.append(key)

      pm = Mock(sock={'sendcan': trap}, send=receive)
      with (patch.object(card, 'Params', return_value=params), patch.object(cruise_ext, 'Params', return_value=params),
            patch.object(params, 'put_bool', checked_bool), patch.object(params, 'put', sync_put),
            patch.object(card.messaging, 'sub_sock', return_value=object()), patch.object(card.messaging, 'SubMaster', return_value=sm),
            patch.object(card.messaging, 'PubMaster', return_value=pm), patch.object(card.messaging, 'drain_sock_raw') as drain,
            patch.object(card, 'can_comm_callbacks', return_value=(trap, trap)), patch.object(card, 'get_car', trap),
            patch.object(ci, 'init', trap), patch.object(ci, 'apply', trap)):
        if mode == 'failed_clear':
          try:
            card.Car(ci, ri)
          except RuntimeError as exc:
            assert str(exc) == 'stale MDX readiness request'
          else:
            raise AssertionError('started with an uncleared request')
          assert params.get('CarParams') is None and params.get('CarParamsSP') is None and not messages
          assert writes == [('ControlsReady', False, True)]
          trap.assert_not_called()
          counts['refused'] += 1
          return
        app = card.Car(ci, ri)
        counts['starts'] += 1
        with card.car.CarParams.from_bytes(params.get('CarParams')) as cp:
          assert cp.passive and cp.dashcamOnly and cp.openpilotLongitudinalControl == alpha
          assert len(cp.safetyConfigs) == 1 and str(cp.safetyConfigs[0].safetyModel) == 'noOutput'
        assert params.get('CarParamsSP') and not params.get_bool('ControlsReady')
        for fault in (False, True, True, False):
          with card.log.Event.from_bytes(encode(fixture.frames(stock=True, fault=fault))) as sample:
            packet = sample.as_builder()
            packet.logMonoTime = (sm.frame + 2) * 10_000_000
            drain.return_value = [packet.to_bytes()]
          app.step()
          counts['steps'] += 1
        # Direct callers must not enter the generic init path or reuse an
        # event flag as proof of success. Both states must refuse dispatch.
        for already_initialized in (False, True):
          app.initialized_prev = already_initialized
          app.controls_update(app.CS_prev, sm['carControl'], sm['carControlSP'])
        trap.assert_not_called()
        assert not params.get_bool('ControlsReady')
        assert writes == ([] if mode == 'clean' else [('ControlsReady', False, True)])
        assert messages.count('carParams') == messages.count('carParamsSP') == 1
        assert messages.count('carState') == messages.count('carStateSP') == messages.count('carOutput') == 4
        counts['reports'] += len(messages)
      # New handle to the same disposable store, not a device restart.
      reread = card.Params(tmp)
      assert not reread.get_bool('ControlsReady') and reread.get('LongitudinalPersonality') == 0
      assert reread.get('CarParams') == params.get('CarParams') and reread.get('CarParamsSP') == params.get('CarParamsSP')
      assert reread.get('OnroadScreenOffBrightness') == 3 and reread.get('OnroadScreenOffTimer') == 15

  for alpha in (False, True):
    for mode in ('clean', 'restart', 'failed_clear'):
      check_one(alpha, mode)
  return counts
