#include "shelly_3ct63_phase_frame_stage.h"

using usp_shelly_stage::ThreePhaseFrame;
using usp_shelly_stage::SelectedThreePhaseSample;

ThreePhaseFrame shelly_3ct63_future_only_decode(const char *body) {
  return usp_shelly_stage::parse_3ct63_frame(body);
}

SelectedThreePhaseSample shelly_3ct63_future_only_selection(
    const ThreePhaseFrame &frame, int selected) {
  return usp_shelly_stage::select_3ct63_phase(frame, selected);
}
