"""Write the sorting cell's assembly plan with exact part id ranges (ids follow make_sorting_cell.py's order):

    uv run python samples/sorting_cell_steps.py projects/sorting-cell/steps.yaml
"""
import sys

import yaml


def r(base, a, b=None):
    b = a if b is None else b
    return [f"{base}_{i}" for i in range(a, b + 1)]


FRONT_LOW = {"azimuth": 18, "elevation": 12}
BACK = {"azimuth": 150, "elevation": 30}
STEPS = [
    # ---------------- frame
    dict(title="Stand the legs and fit the feet",
         parts=r("aluminium_extrusion_40x40_l800", 1, 4) + r("levelling_foot_60", 1, 4),
         directions={f"levelling_foot_60_{i}": "-z" for i in range(1, 5)},
         text="Stand the four 800 mm extrusions upright at the corners. Screw a levelling foot into the bottom of each leg until about 20 mm of thread shows.",
         tools=["13 mm spanner"]),
    dict(title="Fit the lower rails",
         parts=r("aluminium_extrusion_40x40_l1120", 1, 2) + r("aluminium_extrusion_40x40_l620", 1, 2),
         text="Place the two 1120 mm rails along the long sides and the two 620 mm rails across the ends, 200 mm above the floor, between the legs."),
    dict(title="Bracket the lower corners",
         parts=r("corner_bracket_40", 1, 8) + r("m8_t_slot_nut", 1, 16) + r("m8x16_socket_head_screw", 1, 16),
         text="Fit a corner bracket under each rail end, against the leg. Drop a T-slot nut into the rail and the leg for each bracket and fasten it with two M8 screws.",
         tools=["6 mm hex key"], note="Leave the screws snug, not tight, until the frame is square."),
    dict(title="Lay in the shelf panel",
         parts=["shelf_panel_hdpe_1120x680_1"] + r("m5_t_slot_nut", 1, 4) + r("m5x12_button_head_screw", 1, 4),
         text="Drop four M5 T-slot nuts into the top slots of the long lower rails. Lay the shelf panel on the rails and fix it with four M5 screws.",
         tools=["3 mm hex key"], note="Fit the shelf now: it won't pass between the upper rails later."),
    dict(title="Fit the upper rails",
         parts=r("aluminium_extrusion_40x40_l1120", 3, 4) + r("aluminium_extrusion_40x40_l620", 3, 4),
         text="Place the upper rails between the legs with their top faces flush with the tops of the legs."),
    dict(title="Bracket the upper corners",
         parts=r("corner_bracket_40", 9, 16) + r("m8_t_slot_nut", 17, 32) + r("m8x16_socket_head_screw", 17, 32),
         text="Fit the eight upper corner brackets the same way as the lower ones. Check the frame is square by measuring both diagonals, then tighten every frame screw.",
         tools=["6 mm hex key", "Tape measure"]),
    dict(title="Fit the worktop",
         parts=r("m6_t_slot_nut", 1, 8) + ["worktop_plate_1200x700_1"] + r("m6x16_countersunk_screw", 1, 8),
         text="Drop eight M6 T-slot nuts into the top slots of the upper rails. Lay the worktop plate on the frame, line up the countersunk holes and fix it with eight M6 countersunk screws.",
         tools=["4 mm hex key"]),
    # ---------------- control enclosure
    dict(title="Fit the control enclosure", follow=True,
         parts=r("enclosure_mounting_foot", 1, 4) + ["control_enclosure_500x500x210_1"] + r("cable_gland_16", 1, 4)
               + r("m5x20_socket_head_screw", 1, 4),
         direction="-y", camera=FRONT_LOW,
         text="Fit the four cable glands to the top of the enclosure. Slide the enclosure onto the shelf from the front on its four mounting feet and screw it down from inside.",
         tools=["4 mm hex key", "Gland spanner"]),
    dict(title="Fit the mounting plate, DIN rails and ducts", follow=True,
         parts=["mounting_plate_470x470_1"] + r("din_rail_ts35_l440", 1, 2) + r("m4x6_button_head_screw", 1, 4)
               + r("slotted_cable_duct_40x60_l440", 1, 3),
         direction="-y", camera=FRONT_LOW,
         text="Fit the mounting plate against the back wall. Screw the two DIN rails across it, then fit the three slotted cable ducts above, between and below the rails."),
    dict(title="Clip on the power and safety devices",
         parts=r("miniature_circuit_breaker_1p", 1, 2) + ["power_supply_24v_120w_1", "contactor_24vdc_1", "safety_relay_1"],
         direction="-y", camera=FRONT_LOW,
         text="On the upper DIN rail, from the left: clip on the two circuit breakers, the 24 V power supply, the contactor and the yellow safety relay."),
    dict(title="Clip on the PLC, driver and terminals",
         parts=["plc_cpu_1"] + r("plc_digital_i_o_module", 1, 2) + ["stepper_driver_1"] + r("terminal_block_2_5mm2_blue", 1, 3)
               + r("terminal_block_2_5mm2", 1, 9) + r("din_rail_end_stop", 1, 2),
         direction="-y", camera=FRONT_LOW,
         text="On the lower DIN rail, from the left: clip on the PLC, its two I/O modules and the stepper driver. Then fit the twelve terminal blocks between two end stops, a blue one every fourth block.",
         note="Push each I/O module against the PLC so the side connectors engage."),
    # ---------------- conveyor
    dict(title="Bolt down the conveyor stands",
         parts=r("conveyor_stand_20x116x50", 1, 2) + r("m6x60_socket_head_screw", 1, 4),
         text="Place the two conveyor stands on the worktop at the front, 600 mm apart, and fix each with two M6 × 60 screws.",
         tools=["5 mm hex key"]),
    dict(title="Fit the back side plate",
         parts=["conveyor_side_plate_940_2"] + r("m5x12_button_head_screw", 7, 8),
         direction="+y",
         text="Screw the back side plate to the back faces of both stands with two M5 screws, axle holes at the top.",
         tools=["3 mm hex key"]),
    dict(title="Fit the rollers and belt",
         parts=["conveyor_belt_100mm_1", "conveyor_drive_roller_1", "conveyor_idler_roller_1"],
         direction="-y",
         text="Loop the belt around the drive roller and the idler roller. Slide the rollers in from the front so their axles go through the holes in the back side plate, the drive roller at the left (infeed) end.",
         note="Check the arrow on the belt points to the right, the direction parts travel."),
    dict(title="Fit the front side plate",
         parts=["conveyor_side_plate_940_1"] + r("m5x12_button_head_screw", 5, 6),
         direction="-y",
         text="Slide the front side plate over the roller axles and screw it to the stands with two M5 screws.",
         tools=["3 mm hex key"]),
    dict(title="Fit the flange bearings", zoom=2.2, directions={"flange_bearing_12mm_1": "-y", "flange_bearing_12mm_2": "+y", "flange_bearing_12mm_3": "-y", "flange_bearing_12mm_4": "+y"},
         parts=r("flange_bearing_12mm", 1, 4) + r("m6x10_socket_head_screw", 1, 8),
         text="Slide a flange bearing over each end of both roller axles and screw it to the side plate with two M6 screws.",
         tools=["5 mm hex key"]),
    dict(title="Fit the gear motor", zoom=2.5,
         parts=["right_angle_gear_motor_40w_1", "gear_motor_torque_arm_1", "m6x12_socket_head_screw_1"],
         direction="-y",
         text="Push the gear motor's hollow shaft onto the front end of the drive roller axle at the left end, motor body pointing along the conveyor. Fit the torque arm and screw it to the front side plate.",
         tools=["5 mm hex key"], note="Don't force the motor on: line up the key in the axle first."),
    dict(title="Fit the guides, end stop and part sensor", zoom=1.6,
         parts=r("guide_rail_bracket", 1, 4) + r("side_guide_bar_800", 1, 2) + r("m4x10_socket_head_screw", 1, 6)
               + ["end_stop_plate_1", "inductive_proximity_sensor_18_1"] + r("m18_jam_nut", 1, 2),
         text="Screw the four guide brackets to the tops of the side plates and fit the two guide bars along the belt. Fit the end stop plate between the bars at the right end, then fix the inductive sensor through it with a jam nut on each side.",
         tools=["3 mm hex key", "24 mm spanner"], note="Set the sensor face 1 mm behind the end stop plate."),
    dict(title="Fit the infeed and colour sensors", zoom=1.8,
         parts=r("sensor_mounting_bracket", 1, 2) + r("m4x10_button_head_screw", 1, 4)
               + ["diffuse_photoelectric_sensor_1", "colour_sensor_1"] + r("m3x30_socket_head_screw", 1, 4),
         camera=BACK,
         text="Screw the two sensor brackets to the back side plate. Fit the photoelectric sensor on the left bracket and the colour sensor on the right one, both looking across the belt.",
         tools=["2.5 mm hex key"]),
    # ---------------- pick-and-place axis
    dict(title="Fit the gantry uprights",
         parts=r("upright_foot_plate_100x100", 1, 2) + r("m6x16_socket_head_screw", 1, 8) + r("aluminium_extrusion_40x40_l320", 1, 2)
               + r("corner_bracket_40", 17, 20) + r("m8x16_socket_head_screw", 33, 40) + r("m8_t_slot_nut", 33, 36),
         text="Screw the two foot plates to the worktop behind the conveyor's right end. Stand a 320 mm upright on each and fix it with a corner bracket on either side.",
         tools=["5 mm hex key", "6 mm hex key"]),
    dict(title="Fit the gantry beam",
         parts=["aluminium_extrusion_40x80_l620_1"] + r("corner_bracket_40", 21, 22) + r("m8x16_socket_head_screw", 41, 44)
               + r("m8_t_slot_nut", 37, 40),
         text="Lay the 40 × 80 beam across the tops of the uprights, centred, with the wide faces vertical. Fix it with a corner bracket on the inside of each upright.",
         tools=["6 mm hex key"]),
    dict(title="Fit the linear rail", zoom=1.6,
         parts=r("m3_t_slot_nut", 1, 8) + ["mgn15_linear_rail_l600_1"] + r("m3x10_socket_head_screw", 1, 8),
         text="Drop eight M3 T-slot nuts into the top slot of the beam. Lay the linear rail on top, centred, and fix it with eight M3 screws.",
         tools=["2.5 mm hex key"], note="Tighten from the middle outwards, keeping the rail straight against a ruler."),
    dict(title="Fit the carriage and plate", zoom=2.5, directions={"mgn15h_carriage_1": "-y"},
         parts=["mgn15h_carriage_1", "carriage_plate_140x90_1"] + r("m4x12_socket_head_screw", 1, 4),
         text="Slide the carriage onto the rail from the front end. Screw the carriage plate on top with four M4 screws, the long end pointing over the conveyor.",
         tools=["3 mm hex key"], note="Keep the carriage on the rail: its ball bearings fall out if it slides off."),
    dict(title="Fit the motor and pulleys", zoom=1.4,
         parts=["motor_mount_u_bracket_1", "idler_u_bracket_1"] + r("m5x12_socket_head_screw", 1, 4) + r("m5_t_slot_nut", 5, 8)
               + ["nema_23_stepper_motor_1"] + r("m5x10_socket_head_screw", 1, 4)
               + ["gt2_pulley_20t_8mm_bore_1", "gt2_idler_pulley_20t_1", "m5x35_shoulder_bolt_1"],
         camera={"azimuth": 70, "elevation": 25},
         text="Screw the motor U-bracket to the back end of the beam's right face and the idler U-bracket to the front end. Fit the stepper motor to the outside of the back bracket, the pulley on its shaft, and the idler pulley on its shoulder bolt.",
         tools=["4 mm hex key", "1.5 mm hex key"]),
    dict(title="Fit the timing belt", zoom=1.4,
         parts=["gt2_timing_belt_6mm_1", "belt_clamp_1"] + r("m4x12_socket_head_screw", 5, 6),
         camera={"azimuth": 70, "elevation": 25},
         text="Loop the timing belt around both pulleys. Clamp it to the carriage plate with the belt clamp and two M4 screws.",
         tools=["3 mm hex key"], note="Tension the belt until it deflects about 5 mm under a light finger press."),
    dict(title="Fit the lifting cylinder and vacuum cup", zoom=2.2,
         parts=["z_axis_bracket_1"] + r("m5x16_socket_head_screw", 1, 2) + ["compact_guided_cylinder_20x100_1"]
               + r("m5x40_socket_head_screw", 1, 2) + ["vacuum_cup_holder_1", "vacuum_cup_30mm_1", "vacuum_ejector_1"],
         camera={"azimuth": 20, "elevation": 20},
         text="Screw the Z-axis bracket to the end of the carriage plate and the guided cylinder to the bracket, rods down. Screw the vacuum cup holder and cup into the cylinder plate, and fit the vacuum ejector on the carriage plate.",
         tools=["4 mm hex key", "14 mm spanner"]),
    dict(title="Fit the cable chain and limit switches", zoom=1.4,
         parts=["cable_chain_tray_1"] + r("m5x8_button_head_screw", 1, 5) + r("m5_t_slot_nut", 9, 13)
               + ["cable_chain_15x20_1", "cable_chain_mounting_bracket_1"] + r("limit_switch_bracket", 1, 2)
               + r("roller_lever_limit_switch", 1, 2) + r("m4x25_socket_head_screw", 1, 4),
         camera={"azimuth": -20, "elevation": 25},
         text="Screw the cable chain tray to the beam's left face. Lay the cable chain in the tray and fix its moving end to the carriage plate with the mounting bracket. Fit a limit switch on a bracket at each end of the beam.",
         tools=["3 mm hex key"]),
    # ---------------- bins, pneumatics, cabling
    dict(title="Fit the bins",
         parts=["bin_locator_plate_1"] + r("m5x12_countersunk_screw", 1, 4) + ["accept_bin_1", "reject_bin_1"],
         text="Screw the bin locator plate to the worktop between the gantry uprights. Set the green accept bin at the front and the red reject bin behind it.",
         tools=["3 mm hex key"]),
    dict(title="Fit the air service unit and valves",
         parts=["service_unit_bracket_1"] + r("m5x10_button_head_screw", 1, 2) + r("m5_t_slot_nut", 14, 15)
               + ["filter_regulator_with_gauge_1"] + r("push_in_fitting_8mm", 1, 3) + ["valve_manifold_2_station_1"]
               + r("m5x30_socket_head_screw", 1, 2) + r("solenoid_valve_5_2_24vdc", 1, 2) + r("push_in_fitting_6mm", 1, 4)
               + r("exhaust_silencer_1_8", 1, 2),
         camera={"azimuth": -45, "elevation": 25},
         text="Screw the service unit bracket to the left end of the frame and fit the filter regulator into it. Screw the valve manifold to the worktop at the back left and fit the two solenoid valves, silencers and push-in fittings.",
         tools=["4 mm hex key", "14 mm spanner"], note="Wrap PTFE tape on threaded fittings, never on push-in ends."),
    dict(title="Route the cables",
         parts=r("cable_pass_through_grommet_50", 1, 3) + ["cable_gland_20_1", "stepper_motor_cable_1", "sensor_cable_inductive_1",
                                                           "sensor_cable_colour_1", "sensor_cable_photoelectric_1", "gear_motor_cable_1",
                                                           "main_power_cable_1"],
         direction="+z", distance=0.4, directions={"cable_gland_20_1": "+x"},
         text="Fit the three grommets in the worktop and the large cable gland in the right side of the enclosure. Run the motor and sensor cables across the worktop, down through the grommets and into the enclosure's top glands. Run the main power cable out of the side gland to the floor.",
         note="Keep the stepper motor cable away from the sensor cables where you can."),
    dict(title="Connect the air hoses",
         parts=["air_hose_8mm_supply_1", "air_hose_6mm_valve_1_1", "air_hose_6mm_valve_2_1"],
         direction="+z", distance=0.4,
         text="Connect the 8 mm supply hose from the filter regulator, under the worktop and up through the back left grommet, to the manifold. Run the two 6 mm hoses from the valves to the cable chain.",
         tools=["Hose cutter"]),
    dict(title="Close up the enclosure",
         parts=r("cable_duct_cover_l440", 1, 3) + ["enclosure_door_500x500_1"] + r("enclosure_door_hinge", 1, 2) + ["quarter_turn_lock_1"],
         direction="-y", camera=FRONT_LOW,
         text="Clip the covers onto the three cable ducts. Hang the door on its two hinges and close it with the quarter-turn lock.",
         tools=["Quarter-turn key"]),
    # ---------------- guarding
    dict(title="Fit the guard posts",
         parts=r("aluminium_extrusion_30x30_l630", 1, 4) + r("corner_bracket_30", 1, 4) + r("m6x16_socket_head_screw", 9, 16)
               + r("m6_t_slot_nut", 9, 12),
         text="Stand a 630 mm post on each corner of the worktop and fix it with a corner bracket on the inside.",
         tools=["5 mm hex key"]),
    dict(title="Fit the guard top frame",
         parts=r("aluminium_extrusion_30x30_l1140", 1, 2) + r("aluminium_extrusion_30x30_l640", 1, 2) + r("corner_bracket_30", 5, 12)
               + r("m6x16_socket_head_screw", 17, 32) + r("m6_t_slot_nut", 13, 28),
         text="Fit the two long and two short top rails between the tops of the posts. Fix each rail end with a corner bracket underneath.",
         tools=["5 mm hex key"]),
    dict(title="Fit the guard panels",
         parts=["polycarbonate_guard_panel_back_1", "polycarbonate_guard_panel_left_1", "polycarbonate_guard_panel_right_1"]
               + r("m5x10_button_head_screw", 3, 14) + r("m5_t_slot_nut", 16, 27),
         directions={"polycarbonate_guard_panel_back_1": "+y", "polycarbonate_guard_panel_left_1": "-x",
                     "polycarbonate_guard_panel_right_1": "+x"},
         text="Screw the back panel and the two end panels to the outside faces of the posts with four M5 screws each. The left panel has the infeed window, level with the conveyor; the right panel stops short of the front post, which carries the console.",
         tools=["3 mm hex key"], note="Peel the protective film off after fitting, not before."),
    dict(title="Hang the guard door",
         parts=["guard_door_frame_1", "polycarbonate_door_panel_1"] + r("door_hinge_30", 1, 2) + r("m5x10_button_head_screw", 15, 16)
               + r("m5_t_slot_nut", 28, 29),
         direction="-y",
         text="Slide the door panel into the door frame. Screw the two hinges to the front left post and hang the door on them.",
         tools=["3 mm hex key"]),
    dict(title="Fit the handle and interlock", zoom=2.0,
         parts=["door_handle_120_1"] + r("m5x16_socket_head_screw", 3, 4) + ["safety_interlock_switch_1"] + r("m5x30_socket_head_screw", 3, 4)
               + ["interlock_actuator_1"] + r("m4x12_button_head_screw", 1, 2),
         direction="-y",
         text="Screw the handle to the right side of the door. Fit the safety interlock switch to the front right post and its actuator to the door, so the actuator enters the switch head when the door closes.",
         tools=["4 mm hex key"], note="The machine must not start with the door open: test the interlock before first use."),
    # ---------------- console and tower light
    dict(title="Fit the operator console",
         parts=r("console_mounting_bracket", 1, 2) + r("m5x10_button_head_screw", 17, 22) + r("m5_t_slot_nut", 30, 33)
               + ["operator_console_enclosure_1"],
         direction="+x",
         text="Screw the two console brackets to the outside of the front right post. Hang the operator console on them and screw it on from inside.",
         tools=["3 mm hex key"]),
    dict(title="Fit the E-stop, buttons and HMI", zoom=1.8,
         parts=["hmi_touch_panel_7in_1", "emergency_stop_legend_plate_60_1", "emergency_stop_button_40mm_1", "pushbutton_22mm_green_1",
                "pushbutton_22mm_red_1", "pushbutton_22mm_blue_1", "selector_switch_22mm_2_position_1"]
               + r("console_cable_gland", 1, 2) + ["console_cable_1"],
         direction="-y", camera={"azimuth": 30, "elevation": 15},
         text="Fit the HMI into the top cut-out. Below it, fit the E-stop through its yellow legend plate, then the green start, red stop and blue reset buttons in a row, and the mode selector under them. Fit the glands underneath and run the console cable down to the enclosure.",
         tools=["Ring nut spanner"], note="Twist the E-stop to check it latches down and releases."),
    dict(title="Fit the tower light",
         parts=["tower_light_mounting_base_1", "tower_light_pole_160_1", "tower_light_base_unit_1", "tower_light_module_green_1",
                "tower_light_module_amber_1", "tower_light_module_red_1", "tower_light_cap_1"],
         direction="+z",
         text="Screw the mounting base to the top of the back right post and fit the pole. Stack the modules on the base unit, green at the bottom, then amber and red, and finish with the cap."),
]

out = {"title": "Parts Sorting Cell",
       "credit": "Example machine modelled for Assembly Studio (samples/make_sorting_cell.py)",
       "camera": {"azimuth": 35, "elevation": 28},
       "steps": []}
FASTENER = ("screw", "bolt", "_nut_", "jam_nut")
for s in STEPS:
    step = {"title": s["title"], "parts": s["parts"], "text": s["text"], "direction": s.get("direction", "auto"),
            "distance": s.get("distance", 1.0), "tools": s.get("tools", []), "note": s.get("note", "")}
    dirs = dict(s.get("directions", {}))
    if step["direction"] != "auto" and not s.get("follow"):   # screws in a sliding step find their own way
        for pid in s["parts"]:
            if any(f in pid + "_" for f in FASTENER) and pid not in dirs:
                dirs[pid] = "auto"
    if "zoom" in s:
        step["zoom"] = s["zoom"]
    if dirs:
        step["directions"] = dirs
    if "camera" in s:
        step["camera"] = s["camera"]
    out["steps"].append(step)
header = ("# Parts Sorting Cell: assembly order planned by Claude (frame, enclosure, conveyor, pick-and-place axis,\n"
          "# pneumatics and cabling, guarding, console, tower light). Generated with exact id ranges; edit freely.\n")
open(sys.argv[1], "w", encoding="utf-8").write(header + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=110))
print(f"{len(out['steps'])} steps, {sum(len(s['parts']) for s in out['steps'])} part slots")
