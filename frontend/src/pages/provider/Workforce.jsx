import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Mail, RefreshCw, ShieldCheck, Trash2, UserPlus, Users } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import { MEMBERSHIP_ROLE_LABELS } from "../../lib/constants";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  PageLoader,
  Select,
  Stat,
  StatusBadge,
  Tabs,
} from "../../components/ui";

const GRANTABLE_ROLES = {
  owner: MEMBERSHIP_ROLE_LABELS,
  admin: Object.fromEntries(Object.entries(MEMBERSHIP_ROLE_LABELS).filter(([value]) => value !== "owner")),
  hr_manager: {
    staff: MEMBERSHIP_ROLE_LABELS.staff,
    hr_manager: MEMBERSHIP_ROLE_LABELS.hr_manager,
    customer_service: MEMBERSHIP_ROLE_LABELS.customer_service,
    broker_relationship_manager: MEMBERSHIP_ROLE_LABELS.broker_relationship_manager,
    agent: MEMBERSHIP_ROLE_LABELS.agent,
  },
  broker_relationship_manager: {
    agent: MEMBERSHIP_ROLE_LABELS.agent,
    customer_service: MEMBERSHIP_ROLE_LABELS.customer_service,
  },
  sales_manager: { agent: MEMBERSHIP_ROLE_LABELS.agent },
};

const emptyInvitation = { email: "", role: "staff", department: "", message: "" };

export default function Workforce() {
  const { user, refresh } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const memberships = user?.memberships || [];
  const [orgId, setOrgId] = useState(memberships[0]?.organization_id || "");
  const [tab, setTab] = useState("employees");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [departmentOpen, setDepartmentOpen] = useState(false);
  const [inviteForm, setInviteForm] = useState(emptyInvitation);
  const [departmentForm, setDepartmentForm] = useState({ name: "", description: "" });
  const [error, setError] = useState("");

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["workforce"] });
    refresh();
  };

  const summary = useQuery({
    queryKey: ["workforce", "summary", orgId],
    queryFn: async () => (await api.get(`/organizations/${orgId}/workforce/`)).data,
    enabled: Boolean(orgId),
  });
  const employees = useQuery({
    queryKey: ["workforce", "employees", orgId],
    queryFn: async () => listData(await api.get(`/organizations/${orgId}/employees/`)),
    enabled: Boolean(orgId) && tab === "employees",
  });
  const invitations = useQuery({
    queryKey: ["workforce", "invitations", orgId],
    queryFn: async () => listData(await api.get(`/organizations/invitations/?organization=${orgId}`)),
    enabled: Boolean(orgId) && tab === "invitations",
  });
  const departments = useQuery({
    queryKey: ["workforce", "departments", orgId],
    queryFn: async () => listData(await api.get(`/organizations/departments/?organization=${orgId}`)),
    enabled: Boolean(orgId),
  });

  const canManage = Boolean(summary.data?.can_manage);
  const grantableRoles = useMemo(
    () => GRANTABLE_ROLES[summary.data?.role] || (canManage ? MEMBERSHIP_ROLE_LABELS : {}),
    [summary.data?.role, canManage]
  );

  const invitationMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        organization: orgId,
        email: inviteForm.email,
        role: inviteForm.role,
        message: inviteForm.message,
      };
      if (inviteForm.department) payload.department = inviteForm.department;
      return (await api.post("/organizations/invitations/", payload)).data;
    },
    onSuccess: () => {
      setInviteOpen(false);
      setInviteForm(emptyInvitation);
      setError("");
      setTab("invitations");
      invalidate();
      toast.push("Invitation created.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });
  const invitationAction = useMutation({
    mutationFn: async ({ id, action }) => (await api.post(`/organizations/invitations/${id}/${action}/`)).data,
    onSuccess: (_, variables) => {
      invalidate();
      toast.push(variables.action === "revoke" ? "Invitation revoked." : "Invitation refreshed.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });
  const memberMutation = useMutation({
    mutationFn: async ({ id, payload }) => (await api.patch(`/organizations/${orgId}/members/${id}/`, payload)).data,
    onSuccess: () => {
      invalidate();
      toast.push("Employee details updated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });
  const departmentMutation = useMutation({
    mutationFn: async ({ action, id }) => {
      if (action === "delete") return api.delete(`/organizations/departments/${id}/`);
      return api.post("/organizations/departments/", { organization: orgId, ...departmentForm });
    },
    onSuccess: () => {
      setDepartmentOpen(false);
      setDepartmentForm({ name: "", description: "" });
      invalidate();
      toast.push("Department saved.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (!memberships.length) {
    return <Alert title="No organisation membership">Ask a platform administrator to link your account to an insurer organisation.</Alert>;
  }
  if (summary.isLoading || departments.isLoading) return <PageLoader label="Loading workforce…" />;
  if (summary.isError) return <Alert title="We couldn't load the workforce">{getErrorMessage(summary.error)}</Alert>;

  const counts = summary.data.counts || {};
  const departmentRows = listData(departments.data);
  const invitationRows = listData(invitations.data);
  const employeeRows = listData(employees.data);

  return (
    <div>
      <PageHeader
        eyebrow="Insurer operations"
        title="Workforce & permissions"
        description="Invite employees, manage departments and assign organisation roles. Access follows the active membership in this organisation."
        actions={
          <>
            <Select
              aria-label="Organisation"
              value={orgId}
              onChange={(event) => setOrgId(event.target.value)}
              options={memberships.map((membership) => ({
                value: membership.organization_id,
                label: membership.organization_name,
              }))}
              className="min-w-48"
            />
            {canManage && (
              <Button icon={UserPlus} onClick={() => { setError(""); setInviteOpen(true); }}>
                Invite employee
              </Button>
            )}
          </>
        }
      />

      {error && <Alert className="mb-4">{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={Users} label="Active employees" value={counts.employees ?? 0} />
        <Stat icon={Mail} label="Pending invitations" value={counts.pending_invitations ?? 0} tone="amber" />
        <Stat icon={Building2} label="Departments" value={counts.departments ?? 0} tone="blue" />
        <Stat icon={ShieldCheck} label="Suspended" value={counts.suspended ?? 0} tone="red" />
      </div>

      <div className="mt-6 surface overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-ink-100 p-4 sm:flex-row sm:items-center sm:justify-between">
          <Tabs
            tabs={[
              { value: "employees", label: "Employees", count: counts.employees ?? 0 },
              { value: "invitations", label: "Invitations", count: counts.pending_invitations ?? 0 },
              { value: "departments", label: "Departments", count: counts.departments ?? 0 },
            ]}
            active={tab}
            onChange={setTab}
          />
          {tab === "departments" && canManage && (
            <Button size="sm" variant="secondary" onClick={() => { setError(""); setDepartmentOpen(true); }}>
              Add department
            </Button>
          )}
        </div>

        {tab === "employees" && (
          <div className="overflow-x-auto p-4">
            {employeeRows.length === 0 ? (
              <EmptyState icon={Users} title="No employees found" description="Invite an employee to build your insurer team." />
            ) : (
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-ink-400">
                  <tr>
                    <th className="pb-3">Employee</th>
                    <th className="pb-3">Department</th>
                    <th className="pb-3">Role</th>
                    <th className="pb-3">Status</th>
                    <th className="pb-3">Joined</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {employeeRows.map((member) => (
                    <tr key={member.id}>
                      <td className="py-3 pr-4">
                        <p className="font-semibold text-ink-900">{member.user_name}</p>
                        <p className="text-xs text-ink-400">{member.user_email}</p>
                      </td>
                      <td className="py-3 pr-4 text-ink-600">{member.department_name || "—"}</td>
                      <td className="py-3 pr-4">
                        {canManage && Object.keys(grantableRoles).length > 0 ? (
                          <Select
                            aria-label={`Role for ${member.user_email}`}
                            value={member.role}
                            options={Object.entries(grantableRoles).map(([value, label]) => ({ value, label }))}
                            onChange={(event) => memberMutation.mutate({ id: member.id, payload: { role: event.target.value } })}
                            className="min-w-52"
                          />
                        ) : (
                          <Badge>{MEMBERSHIP_ROLE_LABELS[member.role] || member.role}</Badge>
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={member.status} label={member.status} />
                        {canManage && member.status === "active" && (
                          <Button
                            size="sm"
                            variant="danger-soft"
                            className="ml-2"
                            onClick={() => memberMutation.mutate({ id: member.id, payload: { status: "suspended" } })}
                          >
                            Suspend
                          </Button>
                        )}
                        {canManage && member.status !== "active" && (
                          <Button
                            size="sm"
                            variant="secondary"
                            className="ml-2"
                            onClick={() => memberMutation.mutate({ id: member.id, payload: { status: "active" } })}
                          >
                            Activate
                          </Button>
                        )}
                      </td>
                      <td className="py-3 text-xs text-ink-400">{formatDate(member.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {tab === "invitations" && (
          <div className="overflow-x-auto p-4">
            {invitationRows.length === 0 ? (
              <EmptyState icon={Mail} title="No invitations" description="Invite an employee to join this organisation." />
            ) : (
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-ink-400">
                  <tr>
                    <th className="pb-3">Email</th>
                    <th className="pb-3">Role</th>
                    <th className="pb-3">Status</th>
                    <th className="pb-3">Expires</th>
                    <th className="pb-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {invitationRows.map((invitation) => (
                    <tr key={invitation.id}>
                      <td className="py-3 pr-4 font-semibold text-ink-900">{invitation.email}</td>
                      <td className="py-3 pr-4">{invitation.role_label}</td>
                      <td className="py-3 pr-4"><StatusBadge status={invitation.status} /></td>
                      <td className="py-3 pr-4 text-xs text-ink-400">{formatDate(invitation.expires_at)}</td>
                      <td className="py-3">
                        {canManage && invitation.status === "pending" && (
                          <div className="flex gap-2">
                            <Button size="sm" variant="secondary" icon={RefreshCw} onClick={() => invitationAction.mutate({ id: invitation.id, action: "resend" })}>
                              Resend
                            </Button>
                            <Button size="sm" variant="danger-soft" icon={Trash2} onClick={() => invitationAction.mutate({ id: invitation.id, action: "revoke" })}>
                              Revoke
                            </Button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {tab === "departments" && (
          <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">
            {departmentRows.length === 0 ? (
              <EmptyState icon={Building2} title="No departments yet" description="Create departments to organise your workforce." className="sm:col-span-2 xl:col-span-3" />
            ) : (
              departmentRows.map((department) => (
                <div key={department.id} className="rounded-2xl border border-ink-100 bg-ink-50/50 p-4">
                  <p className="font-semibold text-ink-900">{department.name}</p>
                  <p className="mt-1 text-xs text-ink-500">{department.description || "No description."}</p>
                  <div className="mt-3 flex items-center justify-between">
                    <Badge>{department.member_count} members</Badge>
                    {canManage && (
                      <Button size="sm" variant="danger-soft" icon={Trash2} onClick={() => departmentMutation.mutate({ action: "delete", id: department.id })}>
                        Delete
                      </Button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite an employee"
        description="The invitation link is single-use and expires automatically. Access starts only after acceptance."
        footer={
          <>
            <Button variant="secondary" onClick={() => setInviteOpen(false)}>Cancel</Button>
            <Button loading={invitationMutation.isPending} onClick={() => invitationMutation.mutate()}>Send invitation</Button>
          </>
        }
      >
        <div className="grid gap-4">
          <Input label="Email address" type="email" value={inviteForm.email} onChange={(event) => setInviteForm({ ...inviteForm, email: event.target.value })} />
          <Select
            label="Organisation role"
            value={inviteForm.role}
            options={Object.entries(grantableRoles).map(([value, label]) => ({ value, label }))}
            onChange={(event) => setInviteForm({ ...inviteForm, role: event.target.value })}
          />
          <Select
            label="Department"
            value={inviteForm.department}
            placeholder="No department"
            options={departmentRows.map((department) => ({ value: department.id, label: department.name }))}
            onChange={(event) => setInviteForm({ ...inviteForm, department: event.target.value })}
          />
          <Input label="Personal note" value={inviteForm.message} onChange={(event) => setInviteForm({ ...inviteForm, message: event.target.value })} />
        </div>
      </Modal>

      <Modal
        open={departmentOpen}
        onClose={() => setDepartmentOpen(false)}
        title="Add department"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDepartmentOpen(false)}>Cancel</Button>
            <Button loading={departmentMutation.isPending} onClick={() => departmentMutation.mutate({ action: "create" })}>Create department</Button>
          </>
        }
      >
        <div className="grid gap-4">
          <Input label="Department name" value={departmentForm.name} onChange={(event) => setDepartmentForm({ ...departmentForm, name: event.target.value })} />
          <Input label="Description" value={departmentForm.description} onChange={(event) => setDepartmentForm({ ...departmentForm, description: event.target.value })} />
        </div>
      </Modal>
    </div>
  );
}
