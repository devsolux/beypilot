//! Planned events to Linux input operations, and the background-mode rule.
//!
//! Background mode never touches the pointer or the keyboard: on Linux it
//! acts only through AT-SPI on the bound target's elements (`press #N`,
//! `type #N`, `focus #N`), so coordinate input is refused there. Drive mode
//! posts system input through XTest (X11) or the RemoteDesktop portal
//! (Wayland); both use the operations below.

use beypilot_client_core::backend::Input;
use beypilot_client_core::lines::Button;
use beypilot_client_core::plan::{Held, PlannedEvent};
use beypilot_client_core::privacy::TargetBinding;
use beypilot_client_core::protocol::Mode;

use crate::keysyms;

#[derive(Debug, Clone, PartialEq)]
pub enum Op {
    /// Absolute pointer position in global points (X11 root pixels).
    Motion {
        x: f64,
        y: f64,
    },
    Button {
        button: Button,
        press: bool,
    },
    /// X button 4 to 7, `count` clicks.
    Scroll {
        x_button: u8,
        count: u32,
    },
    Key {
        keysym: u32,
        press: bool,
    },
    Sleep {
        ms: u64,
    },
}

pub fn ops(events: &[PlannedEvent]) -> Result<Vec<Op>, String> {
    let mut out = Vec::new();
    for e in events {
        match e {
            PlannedEvent::MouseMove { x, y } => out.push(Op::Motion { x: *x, y: *y }),
            PlannedEvent::MouseDown { button } => out.push(Op::Button {
                button: *button,
                press: true,
            }),
            PlannedEvent::MouseUp { button } => out.push(Op::Button {
                button: *button,
                press: false,
            }),
            PlannedEvent::Scroll { dx, dy } => {
                for (b, n) in keysyms::scroll_buttons(*dx, *dy) {
                    out.push(Op::Scroll { x_button: b, count: n });
                }
            }
            PlannedEvent::KeyDown { key } => out.push(Op::Key {
                keysym: keysyms::keysym(key)?,
                press: true,
            }),
            PlannedEvent::KeyUp { key } => out.push(Op::Key {
                keysym: keysyms::keysym(key)?,
                press: false,
            }),
            PlannedEvent::Unicode { text } => {
                for c in text.chars() {
                    let keysym = keysyms::char_keysym(c).ok_or("bad_command: control character in text")?;
                    out.push(Op::Key { keysym, press: true });
                    out.push(Op::Key { keysym, press: false });
                }
            }
            PlannedEvent::Sleep { ms } => out.push(Op::Sleep { ms: *ms }),
        }
    }
    Ok(out)
}

/// Post `events` in drive mode, pure. Every operation is planned first, so an
/// unknown key refuses the whole batch before anything is sent. `held` follows
/// each event that went out. When `send` fails, everything the agent holds is
/// let go before the error is returned, with what the cut-short event pressed.
pub fn drive(
    events: &[PlannedEvent],
    held: &mut Held,
    send: &mut dyn FnMut(&Op) -> Result<(), String>,
) -> Result<(), String> {
    let planned: Vec<Vec<Op>> = events
        .iter()
        .map(|e| ops(std::slice::from_ref(e)))
        .collect::<Result<_, _>>()?;
    for (event, planned) in events.iter().zip(&planned) {
        for (i, op) in planned.iter().enumerate() {
            let Err(error) = send(op) else { continue };
            // The failed press may have arrived all the same; a release of a
            // key that is up does nothing.
            match *op {
                Op::Key { keysym, press: true } => {
                    let _ = send(&Op::Key { keysym, press: false });
                }
                Op::Button { button, press: true } => {
                    let _ = send(&Op::Button { button, press: false });
                }
                // The other half of a typed character.
                Op::Key { press: false, .. } if i > 0 => {
                    let _ = send(op);
                }
                _ => {}
            }
            let _ = release(held, Held::let_go_events, send);
            return Err(error);
        }
        held.apply(event);
    }
    Ok(())
}

/// Let go of everything in `held` with `events` (`Held::release_events` or
/// `Held::let_go_events`); returns the names. One release that fails does not
/// keep the rest down.
pub fn release(
    held: &mut Held,
    events: fn(&Held) -> Vec<PlannedEvent>,
    send: &mut dyn FnMut(&Op) -> Result<(), String>,
) -> Result<Vec<String>, String> {
    let names = held.names();
    let ups = ops(&events(held))?;
    // Forget them either way: retrying a refused release would only repeat.
    held.clear();
    let failed: Vec<String> = ups.iter().filter_map(|op| send(op).err()).collect();
    match failed.first() {
        Some(why) => Err(format!("input: could not release {}: {why}", names.join(", "))),
        None => Ok(names),
    }
}

/// The keycodes that carry a keysym, each with whether it needs Shift.
pub type Keycodes<'a> = &'a dyn Fn(u32) -> Result<Vec<(u8, bool)>, String>;

/// The keycode XTest presses for `keysym` and the Shift that goes with it;
/// None: not on the keyboard.
pub fn chord(keysym: u32, keycodes: Keycodes) -> Result<Option<(u8, Option<u8>)>, String> {
    let Some((code, shift)) = keycodes(keysym)?.into_iter().min_by_key(|(_, s)| *s) else {
        return Ok(None);
    };
    let shift = if shift {
        keycodes(keysyms::MODIFIERS[0])?.first().map(|(c, _)| *c)
    } else {
        None
    };
    Ok(Some((code, shift)))
}

/// Whether the user holds a modifier. `is_down` is the X server's key state,
/// which also shows what the agent pressed, so the keys in `held` are left
/// out: after `hold control` even `release control` would be refused.
pub fn user_holds_modifier(held: &Held, keycodes: Keycodes, is_down: &dyn Fn(u8) -> bool) -> Result<bool, String> {
    let mut agent = Vec::new();
    for key in held.keys() {
        if let Some((code, shift)) = chord(keysyms::keysym(key)?, keycodes)? {
            agent.push(code);
            agent.extend(shift);
        }
    }
    for keysym in keysyms::MODIFIERS {
        if keycodes(keysym)?.iter().any(|(c, _)| is_down(*c) && !agent.contains(c)) {
            return Ok(true);
        }
    }
    Ok(false)
}

pub const BACKGROUND_REFUSAL: &str = "bad_command: background mode on Linux acts on elements only (press #N, type #N, focus #N); pointer and keys need drive mode";

/// Background and dry-run input: posts nothing. Drive mode gets a real backend.
pub struct ElementsOnly;

impl Input for ElementsOnly {
    fn name(&self) -> &'static str {
        "at-spi"
    }
    fn post(
        &mut self,
        _events: &[PlannedEvent],
        mode: Mode,
        _target: Option<TargetBinding>,
    ) -> Result<&'static str, String> {
        match mode {
            Mode::Background => Err(BACKGROUND_REFUSAL.into()),
            Mode::Drive => Err("bad_command: drive mode was not set up for this session".into()),
            Mode::DryRun | Mode::Guide => Err("bad_command: this mode posts nothing".into()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scroll_commands_keep_the_page_direction() {
        // Public #322: `scroll X Y DX DY` is in screenshot pixels, DY > 0
        // down. 120 px (the brain's NOTCH_PX) are one click.
        use beypilot_client_core::lines::parse;
        use beypilot_client_core::plan::{Mapping, plan};

        let map = Mapping {
            region: [0.0, 0.0, 128.0, 96.0],
            frame: [128, 96],
        };
        let scroll = |s: &str| ops(&plan(&parse(s).unwrap(), &map).unwrap()).unwrap();
        assert_eq!(
            scroll("scroll 64 48 0 360")[1..],
            [Op::Scroll { x_button: 5, count: 3 }]
        );
        assert_eq!(
            scroll("scroll 64 48 80 -120")[1..],
            [
                Op::Scroll { x_button: 4, count: 1 },
                Op::Scroll { x_button: 7, count: 1 },
            ]
        );
        assert_eq!(scroll("scroll 64 48 0 3")[1..], [Op::Scroll { x_button: 5, count: 1 }]);
        assert_eq!(
            scroll("scroll 64 48 -80000 0")[1..],
            [Op::Scroll {
                x_button: 6,
                count: 100
            }]
        );
    }

    #[test]
    fn events_to_ops() {
        let ev = vec![
            PlannedEvent::MouseMove { x: 10.5, y: 20.5 },
            PlannedEvent::MouseDown { button: Button::Left },
            PlannedEvent::MouseUp { button: Button::Left },
            PlannedEvent::Scroll { dx: 0, dy: -6 },
            PlannedEvent::KeyDown { key: "ctrl".into() },
            PlannedEvent::KeyUp { key: "ctrl".into() },
            PlannedEvent::Unicode { text: "é\n".into() },
            PlannedEvent::Sleep { ms: 5 },
        ];
        let o = ops(&ev).unwrap();
        assert_eq!(o[0], Op::Motion { x: 10.5, y: 20.5 });
        assert_eq!(o[3], Op::Scroll { x_button: 5, count: 2 });
        assert_eq!(
            o[4],
            Op::Key {
                keysym: 0xffe3,
                press: true
            }
        );
        assert_eq!(
            &o[6..10],
            &[
                Op::Key {
                    keysym: 0xe9,
                    press: true
                },
                Op::Key {
                    keysym: 0xe9,
                    press: false
                },
                Op::Key {
                    keysym: 0xff0d,
                    press: true
                },
                Op::Key {
                    keysym: 0xff0d,
                    press: false
                },
            ]
        );
        assert!(ops(&[PlannedEvent::KeyDown { key: "hyper".into() }]).is_err());
        assert!(ops(&[PlannedEvent::Unicode { text: "\u{7}".into() }]).is_err());
    }

    fn down(key: &str) -> PlannedEvent {
        PlannedEvent::KeyDown { key: key.into() }
    }

    fn up(key: &str) -> PlannedEvent {
        PlannedEvent::KeyUp { key: key.into() }
    }

    fn key(keysym: u32, press: bool) -> Op {
        Op::Key { keysym, press }
    }

    /// A US keyboard's Shift, Control (also on Caps Lock) and `=`/`+` key.
    fn us(keysym: u32) -> Result<Vec<(u8, bool)>, String> {
        Ok(match keysym {
            0xffe1 => vec![(50, false)],
            0xffe3 => vec![(37, false), (66, false)],
            0x3d => vec![(21, false)],
            0x2b => vec![(21, true)],
            _ => vec![],
        })
    }

    #[test]
    fn keys_the_agent_holds_are_left_out_of_the_guard() {
        let mut held = Held::default();
        let user_holds =
            |held: &Held, codes: &[u8]| user_holds_modifier(held, &us, &|c: u8| codes.contains(&c)).unwrap();
        assert!(!user_holds(&held, &[]));
        assert!(!user_holds(&held, &[21]), "= is not a modifier");
        assert!(user_holds(&held, &[37]), "the user's own control");

        // `hold control` went out: the X server now reports control down.
        drive(&[down("control")], &mut held, &mut |_| Ok(())).unwrap();
        assert!(!user_holds(&held, &[37]), "`release control` must get through");
        assert!(user_holds(&held, &[37, 50]), "the user adds shift");
        assert!(user_holds(&held, &[37, 66]), "the user's control on another key");
        drive(&[up("control")], &mut held, &mut |_| Ok(())).unwrap();
        assert!(user_holds(&held, &[37]), "released: control down is the user again");

        // `hold +` also holds the Shift it needs.
        drive(&[down("+")], &mut held, &mut |_| Ok(())).unwrap();
        assert!(!user_holds(&held, &[21, 50]));
    }

    #[test]
    fn what_the_agent_holds_is_tracked_and_released() {
        let mut held = Held::default();
        let mut sent = Vec::new();
        let mut send = |op: &Op| {
            sent.push(op.clone());
            Ok(())
        };
        let drag = [
            down("ctrl"),
            down("shift"),
            PlannedEvent::MouseMove { x: 5.0, y: 6.0 },
            PlannedEvent::MouseDown { button: Button::Left },
            PlannedEvent::MouseMove { x: 50.0, y: 60.0 },
        ];
        let names = ["ctrl", "shift", "mouse_left"];
        drive(&drag, &mut held, &mut send).unwrap();
        assert_eq!(held.names(), names);
        // `release all` ends the drag where the pointer is.
        assert_eq!(release(&mut held, Held::release_events, &mut send).unwrap(), names);
        assert!(held.is_empty());
        // A stop first goes back to where the button went down.
        drive(&drag, &mut held, &mut send).unwrap();
        assert_eq!(release(&mut held, Held::let_go_events, &mut send).unwrap(), names);
        assert_eq!(release(&mut held, Held::let_go_events, &mut send), Ok(vec![]));

        let button_up = Op::Button {
            button: Button::Left,
            press: false,
        };
        let ups = [button_up, key(0xffe1, false), key(0xffe3, false)];
        assert_eq!(sent[5..8], ups);
        assert_eq!(sent[13], Op::Motion { x: 5.0, y: 6.0 });
        assert_eq!(sent[14..], ups);
    }

    #[test]
    fn a_failed_post_leaves_nothing_down() {
        let typed = PlannedEvent::Unicode { text: "ab".into() };
        let events = [down("ctrl"), typed, down("tab")];
        // Each operation fails once, whether it arrived or not (a portal call
        // that timed out may have): nothing stays down.
        for (fails, arrived) in (0..6).flat_map(|i| [(i, false), (i, true)]) {
            let mut held = Held::default();
            let (mut n, mut out) = (0, Vec::new());
            let result = drive(&events, &mut held, &mut |op| {
                n += 1;
                let failed = n - 1 == fails;
                if !failed || arrived {
                    out.push(op.clone());
                }
                if failed { Err("gone".into()) } else { Ok(()) }
            });
            assert_eq!(result, Err("gone".into()), "{fails}");
            assert!(held.is_empty(), "{fails}");
            for op in &out {
                let Op::Key { keysym, .. } = *op else { unreachable!() };
                let last = out
                    .iter()
                    .rfind(|o| matches!(o, Op::Key { keysym: k, .. } if *k == keysym));
                assert_eq!(last, Some(&key(keysym, false)), "{fails} {arrived}: {out:?}");
            }
        }

        // An unknown key refuses the batch before its first event.
        let mut held = Held::default();
        let mut sent = 0;
        let result = drive(&[down("ctrl"), down("hyper")], &mut held, &mut |_| {
            sent += 1;
            Ok(())
        });
        assert!(result.is_err());
        assert_eq!((sent, held.is_empty()), (0, true));

        // One refused release does not keep the other key down.
        drive(&[down("ctrl"), down("shift")], &mut held, &mut |_| Ok(())).unwrap();
        let mut sent = Vec::new();
        let result = release(&mut held, Held::release_events, &mut |op| {
            sent.push(op.clone());
            if sent.len() == 1 { Err("gone".into()) } else { Ok(()) }
        });
        assert_eq!(result, Err("input: could not release ctrl, shift: gone".into()));
        assert_eq!(sent, [key(0xffe1, false), key(0xffe3, false)]);
        assert!(held.is_empty());
    }

    #[test]
    fn background_never_posts_coordinates() {
        let mut i = ElementsOnly;
        let r = i.post(&[PlannedEvent::MouseMove { x: 1.0, y: 1.0 }], Mode::Background, None);
        assert_eq!(r, Err(BACKGROUND_REFUSAL.into()));
        assert!(i.post(&[], Mode::Guide, None).is_err());
    }
}
