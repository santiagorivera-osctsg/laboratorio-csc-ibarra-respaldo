-- Observaciones / pasos siguientes obligatorias si CUALQUIERA de las preguntas 3, 4 o 5 es «No»
-- (antes solo con «¿Se resolvió con la unidad?» = No). Se completan los registros previos que quedarían fuera de la regla.
update public.megafonia set observaciones = case
    when not llego_unidad then 'La alerta por audio fue suficiente; no se requirió la unidad en sitio.'
    else 'El mensaje no fue acatado; la unidad en sitio resolvió la novedad.'
  end
where sintetico and length(trim(observaciones)) = 0 and not (satisfactorio and llego_unidad and resuelto_unidad);

update public.megafonia set observaciones = '(Sin observaciones: registrado antes de la regla del 01/12/2026.)'
where not sintetico and length(trim(observaciones)) = 0 and not (satisfactorio and llego_unidad and resuelto_unidad);

alter table public.megafonia drop constraint if exists megafonia_obs_si_no_resuelto;
alter table public.megafonia add constraint megafonia_obs_si_alguna_no
  check ((satisfactorio and llego_unidad and resuelto_unidad) or length(trim(observaciones)) > 0);
