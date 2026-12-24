  - id: refresh_outage_ui
    mode: restart
    then:
      - delay: 1ms
      - lambda: |-
          // One group/date/quality/timeline generation per Power paint.
          const auto view = id(outage_client).power_view_frame();
          const uint8_t lang = id(ui_language);
          const auto group = usp_power_atomic_text456::group(view, lang);
          const auto state = usp_power_atomic_text456::status(view, lang);
          const auto summary = usp_power_atomic_text456::summary(view, lang);
          const auto provider = usp_power_atomic_text456::provider(view, lang);
          const auto updated = usp_power_atomic_text456::updated(view, lang);
          const auto now = id(panel_time).now();
          const int minute = now.is_valid() ? now.hour * 60 + now.minute : -1;
          const auto next = usp_power_atomic_text456::next(view, minute, lang);
          usp_lcd_navigation::label_text(
              id(power_outage_group_label), group.c_str());
          usp_lcd_navigation::label_text(id(i18n_043), state.c_str());
          usp_lcd_navigation::label_text(id(i18n_044), summary.c_str());
          usp_lcd_navigation::label_text(
              id(power_outage_next_label), next.c_str());
          usp_lcd_navigation::label_text(
              id(power_outage_provider_label), provider.c_str());
          usp_lcd_navigation::label_text(
              id(power_outage_updated_label), updated.c_str());
          usp_lcd_navigation::button_text(
              id(power_outage_refresh_button),
              usp_power_atomic_text456::refresh(lang));
          lv_obj_set_style_text_color(
              id(power_outage_provider_label),
              lv_color_hex(usp_power_atomic_text456::provider_color(view)),
              LV_PART_MAIN);
          lv_obj_t *segments[8] = {
              id(power_outage_seg0), id(power_outage_seg1),
              id(power_outage_seg2), id(power_outage_seg3),
              id(power_outage_seg4), id(power_outage_seg5),
              id(power_outage_seg6), id(power_outage_seg7)};
          usp_outage_segments::set_background(
              id(power_timeline_base),
              usp_power_timeline::background(
                  view.timeline.confirmed, usp_power_timeline::POWER_GREEN));
          lv_obj_t *legend[] = {
              id(power_timeline_legend_0), id(power_timeline_legend_1),
              id(power_timeline_legend_2), id(power_timeline_legend_3)};
          for (unsigned i = 0; i < 4; ++i)
            usp_lcd_navigation::label_text(
                legend[i], usp_power_timeline::legend(lang, i));
          auto *marker = id(power_now_marker);
          auto *outline = id(power_now_outline);
          const bool show = now.is_valid() && view.timeline.valid;
          if (show) {
            const auto position = usp_power_timeline::power_now(minute);
            if (lv_obj_get_style_x(marker, LV_PART_MAIN) != position.marker)
              lv_obj_set_x(marker, position.marker);
            if (lv_obj_get_style_x(outline, LV_PART_MAIN) != position.outline)
              lv_obj_set_x(outline, position.outline);
          }
          usp_lcd_navigation::hidden(marker, !show);
          usp_lcd_navigation::hidden(outline, !show);
          usp_outage_segments::render_frame(
              view.timeline, segments, 20, 900, view.timeline.valid);

